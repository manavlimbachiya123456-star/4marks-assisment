const BASE = import.meta.env.VITE_API_URL || ''

export const getToken = () => sessionStorage.getItem('token')
export const setToken = (token) => sessionStorage.setItem('token', token)
export const clearToken = () => sessionStorage.removeItem('token')

export async function api(path, body) {
  const headers = { 'Content-Type': 'application/json' }
  if (getToken()) headers.Authorization = `Bearer ${getToken()}`

  let response
  try {
    response = await fetch(`${BASE}/api${path}`, {
      method: body ? 'POST' : 'GET',
      headers,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('Cannot reach the server. Is the backend running?')
  }

  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    // An expired token sends the user back to the login page
    if (response.status === 401 && path !== '/login') window.dispatchEvent(new Event('logout'))
    const message = typeof data.detail === 'string' ? data.detail : 'Something went wrong'
    throw new Error(message)
  }
  return data
}

export const rupees = (value) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 0 })
    .format(Number(value))

"""Builds the demo data as plain Python dicts.

A fixed random seed means everyone gets the same data. The seed script inserts
it into MongoDB, and the evaluation uses it to work out expected answers.
"""

import random
from datetime import date, timedelta
from decimal import Decimal

SEED = 42
MONTHS = [date(2026, 7, 1), date(2026, 8, 1), date(2026, 9, 1)]
LAST_DAY = date(2026, 9, 15)

INSTITUTES = [
    {"id": 1, "name": "Bright Future Academy", "city": "Ahmedabad", "email": "owner@brightfuture.demo", "owner": "Meera Shah"},
    {"id": 2, "name": "Success Point Classes", "city": "Gandhinagar", "email": "owner@successpoint.demo", "owner": "Rakesh Patel"},
]
BATCHES = [("JEE Morning", "4500.00"), ("NEET Evening", "5000.00"), ("Class 10 A", "2500.00"),
           ("Class 12 Science", "3500.00"), ("Foundation 9", "2000.00")]
FIRST_NAMES = ["Aarav", "Diya", "Vivaan", "Ananya", "Rahul", "Priya", "Kunal", "Isha", "Harsh", "Neha",
               "Yash", "Pooja", "Dev", "Kavya", "Manish", "Riya", "Nikhil", "Sneha", "Om", "Tanvi",
               "Jay", "Mansi", "Parth", "Khushi", "Rohan"]
LAST_NAMES = ["Patel", "Shah", "Mehta", "Joshi", "Desai", "Trivedi", "Sharma", "Chauhan", "Bhatt", "Parmar"]


def build_data():
    rng = random.Random(SEED)
    data = {"batches": [], "students": [], "fees": [], "payments": [], "attendance": []}

    all_names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]

    class_days = []
    day = MONTHS[0]
    while day <= LAST_DAY:
        if day.weekday() != 6:  # no classes on Sunday
            class_days.append(day)
        day += timedelta(days=1)

    for institute in INSTITUTES:
        names = rng.sample(all_names, 50)
        batches = []
        for name, fee in BATCHES:
            batch = {"id": len(data["batches"]) + 1, "institute_id": institute["id"],
                     "name": name, "monthly_fee": Decimal(fee)}
            batches.append(batch)
            data["batches"].append(batch)

        for number, name in enumerate(names):
            batch = batches[number % 5]
            student = {"id": len(data["students"]) + 1, "institute_id": institute["id"],
                       "batch_id": batch["id"], "roll_no": f"R{number + 1:03d}", "name": name}
            data["students"].append(student)
            _add_fees(rng, data, student, batch["monthly_fee"])

            attendance_rate = rng.uniform(0.60, 0.98)
            for class_day in class_days:
                data["attendance"].append({
                    "id": len(data["attendance"]) + 1, "institute_id": institute["id"],
                    "student_id": student["id"], "day": class_day,
                    "present": rng.random() < attendance_rate,
                })
    return data


def _add_fees(rng, data, student, amount):
    for month in MONTHS:
        fee = {"id": len(data["fees"]) + 1, "institute_id": student["institute_id"],
               "student_id": student["id"], "month": month, "amount": amount,
               "due_date": month.replace(day=10)}
        data["fees"].append(fee)

        kind = rng.choices(["full", "partial", "none"], weights=[65, 18, 17])[0]
        if kind == "none":
            continue
        paid = amount if kind == "full" else (amount * Decimal(rng.choice(["0.25", "0.50", "0.75"])))
        last = 14 if month == MONTHS[-1] else 25
        data["payments"].append({
            "id": len(data["payments"]) + 1, "institute_id": student["institute_id"],
            "fee_id": fee["id"], "amount": paid.quantize(Decimal("0.01")),
            "paid_on": month.replace(day=rng.randint(1, last)),
            "method": rng.choice(["UPI", "Cash", "Bank"]),
        })

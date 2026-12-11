"""Intentionally defective comparison baseline; not application code."""
def average(rows):
    return sum(row['price_cents'] for row in rows)/len(rows)/100

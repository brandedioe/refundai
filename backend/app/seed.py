"""Synthetic CRM data: 15 customers with order histories.

The data is designed so every branch of the refund policy (docs/REFUND_POLICY.md)
is reachable from the UI without inventing orders:
- damaged / wrong item inside the window        -> approve (R6)
- changed mind inside the window, under $500    -> approve (R7)
- final-sale item                               -> deny   (R2)
- order older than 30 days                      -> deny   (R3)
- refund above $500                             -> escalate (R4)
- flagged customer / amount mismatch / order
  already returned / order still in transit     -> escalate (R1/R5)

Dates are relative to "today" so the 30-day window behaves the same
whenever the demo runs. Seeding is idempotent: it only runs when the
customers table is empty.
"""

from datetime import datetime, timedelta, timezone

from .database import get_sessionmaker, init_db
from .models import Customer, Order


def _days_ago(n: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=n)


CUSTOMERS = [
    {
        "name": "Adaeze Okafor", "email": "adaeze.okafor@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1001", "product_name": "Wireless Noise-Cancelling Headphones",
             "category": "Electronics", "price_usd": 89.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 3, "delivered_days_ago": 2},
            {"order_number": "ORD-1002", "product_name": "Phone Charging Cable (2m)",
             "category": "Electronics", "price_usd": 12.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 40, "delivered_days_ago": 38},
        ],
    },
    {
        "name": "Chinedu Eze", "email": "chinedu.eze@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1003", "product_name": "Running Sneakers",
             "category": "Fashion", "price_usd": 120.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 6, "delivered_days_ago": 4},
        ],
    },
    {
        "name": "Amara Nwosu", "email": "amara.nwosu@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1004", "product_name": "Silk Evening Dress",
             "category": "Fashion", "price_usd": 150.00, "status": "delivered",
             "is_final_sale": True, "order_days_ago": 5, "delivered_days_ago": 3},
        ],
    },
    {
        "name": "Tunde Balogun", "email": "tunde.balogun@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1005", "product_name": "Ceramic Coffee Maker",
             "category": "Home & Kitchen", "price_usd": 75.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 45, "delivered_days_ago": 43},
        ],
    },
    {
        "name": "Fatima Bello", "email": "fatima.bello@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1006", "product_name": "Laptop Pro 14",
             "category": "Electronics", "price_usd": 1200.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 2, "delivered_days_ago": 1},
        ],
    },
    {
        "name": "Emeka Obi", "email": "emeka.obi@example.com", "country": "Nigeria",
        "is_flagged": True, "flag_reason": "Two chargebacks in the last 90 days",
        "orders": [
            {"order_number": "ORD-1007", "product_name": "Smart Watch Series 5",
             "category": "Electronics", "price_usd": 60.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 4, "delivered_days_ago": 2},
        ],
    },
    {
        "name": "Grace Adeyemi", "email": "grace.adeyemi@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1008", "product_name": "Ceramic Vase Set",
             "category": "Home & Kitchen", "price_usd": 45.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 7, "delivered_days_ago": 5},
        ],
    },
    {
        "name": "David Osei", "email": "david.osei@example.com", "country": "Ghana",
        "orders": [
            {"order_number": "ORD-1009", "product_name": "Bluetooth Speaker",
             "category": "Electronics", "price_usd": 55.00, "status": "returned",
             "is_final_sale": False, "order_days_ago": 10, "delivered_days_ago": 8},
        ],
    },
    {
        "name": "Sarah Johnson", "email": "sarah.johnson@example.com", "country": "United States",
        "orders": [
            {"order_number": "ORD-1010", "product_name": "Winter Jacket",
             "category": "Fashion", "price_usd": 480.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 8, "delivered_days_ago": 6},
            {"order_number": "ORD-1011", "product_name": "Wool Scarf",
             "category": "Fashion", "price_usd": 28.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 20, "delivered_days_ago": 18},
        ],
    },
    {
        "name": "Michael Chen", "email": "michael.chen@example.com", "country": "United States",
        "orders": [
            {"order_number": "ORD-1012", "product_name": "4K Action Camera",
             "category": "Electronics", "price_usd": 520.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 2, "delivered_days_ago": 1},
        ],
    },
    {
        "name": "Aisha Mohammed", "email": "aisha.mohammed@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1013", "product_name": "Cotton T-Shirt Pack (3)",
             "category": "Fashion", "price_usd": 35.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 12, "delivered_days_ago": 10},
        ],
    },
    {
        "name": "James Carter", "email": "james.carter@example.com", "country": "United Kingdom",
        "orders": [
            {"order_number": "ORD-1014", "product_name": "Strategy Board Game",
             "category": "Toys & Games", "price_usd": 40.00, "status": "in_transit",
             "is_final_sale": False, "order_days_ago": 2, "delivered_days_ago": None},
        ],
    },
    {
        "name": "Ngozi Eze", "email": "ngozi.eze@example.com", "country": "Nigeria",
        "orders": [
            {"order_number": "ORD-1015", "product_name": "Leather Handbag",
             "category": "Fashion", "price_usd": 200.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 9, "delivered_days_ago": 7},
        ],
    },
    {
        "name": "Olivia Grant", "email": "olivia.grant@example.com", "country": "Canada",
        "orders": [
            {"order_number": "ORD-1016", "product_name": "Yoga Mat Pro",
             "category": "Sports", "price_usd": 99.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 15, "delivered_days_ago": 13},
        ],
    },
    {
        "name": "Kwame Mensah", "email": "kwame.mensah@example.com", "country": "Ghana",
        "orders": [
            {"order_number": "ORD-1017", "product_name": "Mechanical Keyboard",
             "category": "Electronics", "price_usd": 65.00, "status": "delivered",
             "is_final_sale": False, "order_days_ago": 1, "delivered_days_ago": 1},
        ],
    },
]


def seed(db=None):
    """Insert the synthetic customers/orders if the database is empty.
    Returns the number of customers inserted."""
    close = False
    if db is None:
        db = get_sessionmaker()()
        close = True
    try:
        if db.query(Customer).count() > 0:
            return 0
        for c in CUSTOMERS:
            customer = Customer(
                name=c["name"],
                email=c["email"],
                country=c["country"],
                is_flagged=c.get("is_flagged", False),
                flag_reason=c.get("flag_reason"),
            )
            db.add(customer)
            db.flush()
            for o in c["orders"]:
                db.add(Order(
                    order_number=o["order_number"],
                    customer_id=customer.id,
                    product_name=o["product_name"],
                    category=o["category"],
                    price_usd=o["price_usd"],
                    status=o["status"],
                    is_final_sale=o["is_final_sale"],
                    order_date=_days_ago(o["order_days_ago"]),
                    delivered_date=_days_ago(o["delivered_days_ago"]) if o["delivered_days_ago"] else None,
                ))
        db.commit()
        return len(CUSTOMERS)
    finally:
        if close:
            db.close()


if __name__ == "__main__":
    init_db()
    print(f"Seeded {seed()} customers")

# Orders table (for the orders tool, NOT for RAG)

The orders tool looks up an order by its exact order ID. There is no real
database yet, so use a fake table with sample orders for testing.

| Column | Meaning |
| --- | --- |
| order_id | unique order ID |
| sender_id | the sender's account |
| receiver_email | the receiver's email address |
| receiver_notified_at | when the receiver's OTP email was sent (empty until then) |
| pickup_address | where the package is collected |
| destination_address | where it is delivered |
| size_category | small, medium or large |
| weight_kg | entered weight |
| is_fragile | declared as fragile or not |
| price_egp | total price |
| status | current status |
| created_at | when the order was created |
| confirmed_at | when the order was confirmed (starts the 15-minute window) |
| updated_at | last change |
| current_location | the car's current location |
| estimated_arrival | estimated arrival time |

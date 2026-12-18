-- ===========================================================================
-- 02_seed.sql   (SAMPLE DATA, all fake, for testing the chatbot tools)
--
-- Runs automatically right after 01_schema.sql on the first start.
-- It creates 4 fake users (one is an admin) and 13 fake orders. There is one order for every
-- status, plus special cases for the chatbot rules:
--
--   1003 confirmed 5 min ago   -> INSIDE the 15-minute window (free edit/cancel)
--   1004 confirmed 40 min ago  -> OUTSIDE the window (no edit, 50 EGP to cancel)
--   1006 picked_up             -> cancel is NOT allowed any more
--
-- IMPORTANT: times are written as "now() minus X minutes". So they are right
-- on the day you create the database, but "5 minutes ago" becomes older as
-- time passes. For a fresh start run:  docker compose down -v  then  up -d
-- ===========================================================================

-- PRICES AND WEIGHTS: every price follows the pricing doc (50 EGP start fee +
-- distance fee + size fee), using the shortest route on the project map
-- (wasel_agent/map_data.json). Every weight is within the 3 kg limit.
--   1001 21.2 km | 1002 31.0 km | 1003 36.8 km | 1004 27.6 km
--   1005 33.3 km | 1006 27.0 km | 1007 31.0 km | 1008 13.2 km
--   1009 21.8 km | 1010 36.8 km | 1011 31.0 km | 1012 27.6 km
--   1013 21.2 km
-- (The database does not store the distance. It is only used to work out prices.)

-- The triggers from 01_schema.sql would write ONE history row per order, all
-- with the time "now". Here we want a nice story with different times, so we
-- turn the triggers off for this file only, and write the diary ourselves.
SET session_replication_role = replica;


-- ---------------------------------------------------------------------------
-- 3 fake senders (users 1, 2, 3). Phone numbers are not real.
-- ---------------------------------------------------------------------------
-- All four fake accounts have the demo password  Wasel@2026  (stored here only as a scrypt hash).
INSERT INTO users (user_id, name, phone, email, role, password_hash) VALUES
    (1, 'Sara Hassan', '01000000001', 'sara@example.com', 'user',  'scrypt$16384$8$1$Udt7gGZ3X9WGcKoWt+NrXA==$eLuExeNYSOft5+OEV71ag81/X56SaSs/Iw5Zp5Jimz2+332EaHYmg/jqPo1d0q0CbTksAB8bfEePvTdyxBO7aQ=='),
    (2, 'Omar Khaled', '01000000002', 'omar@example.com', 'user',  'scrypt$16384$8$1$GIoF+mT2vGt0lkq19G3rVA==$PF1OpQ+t4vQYs/s/qO0GzzV5tb7CBmjoqOz05qnrJ2uvC7JbxggSP3i0FOA4V7Iod7+3XRHq0Cjb19lslKfjFA=='),
    (3, 'Mona Adel',   '01000000003', 'mona@example.com', 'user',  'scrypt$16384$8$1$F7K8XG6hUxmpY/ATV+5fkw==$dVWNXx/CCWfJJslfDt2Pf8U5PW8TVFwG7E28S5vYh1Vt9jZv0g5hwqDWsdfkzinA/Lteg151hD/gjIvwIB2J7Q=='),
    (4, 'Wasel Admin', '01000000000', 'admin@example.com', 'admin', 'scrypt$16384$8$1$C16sLsN+Cllci7iY/mOBsg==$cvNCbaQXK6jNlOWetZYEt9eOTMnocd4BA9zEEK8cZsWxSVCr9OCgSYz7t31WGl23bSdUn621rI0vrnKn4AHl0A==');


-- ---------------------------------------------------------------------------
-- 13 fake orders. Column order:
-- order_id, sender_id, receiver_email, pickup, destination, size, weight,
-- fragile, price, cancellation_fee, status, created_at, confirmed_at,
-- current_lat, current_lng, estimated_arrival
-- ---------------------------------------------------------------------------
INSERT INTO orders (
    order_id, sender_id, receiver_email, pickup_address, destination_address,
    size_category, weight_kg, is_fragile, price_egp, cancellation_fee_egp,
    status, created_at, confirmed_at, current_lat, current_lng, estimated_arrival
) VALUES
-- 1001: just created, not confirmed yet (confirmed_at is empty)
(1001, 1, 'receiver1@example.com', 'Nasr City, Cairo', 'Mokattam, Cairo',
 'small', 1.5, FALSE, 250.8, 0,
 'created', now() - interval '2 minutes', NULL, NULL, NULL, NULL),

-- 1002: photo was unclear, waiting for a person to review it
(1002, 1, 'receiver2@example.com', 'Nasr City, Cairo', 'Maadi, Cairo',
 'medium', 2.5, TRUE, 357.0, 0,
 'photo_review', now() - interval '10 minutes', NULL, NULL, NULL, NULL),

-- 1003: confirmed 5 minutes ago -> INSIDE the 15-minute window
(1003, 1, 'receiver3@example.com', 'Nasr City, Cairo', 'Zamalek, Cairo',
 'small', 2.0, FALSE, 382.6, 0,
 'confirmed', now() - interval '8 minutes', now() - interval '5 minutes', NULL, NULL,
 now() + interval '40 minutes'),

-- 1004: confirmed 40 minutes ago, car not here yet -> OUTSIDE the window
(1004, 2, 'receiver4@example.com', '6th of October, Giza', 'New Cairo, Cairo',
 'large', 2.8, FALSE, 341.0, 0,
 'confirmed', now() - interval '45 minutes', now() - interval '40 minutes', NULL, NULL,
 now() + interval '50 minutes'),

-- 1005: car is driving to the sender to collect the package
(1005, 2, 'receiver5@example.com', '6th of October, Giza', 'Zamalek, Cairo',
 'medium', 2.2, FALSE, 373.1, 0,
 'heading_to_pickup', now() - interval '30 minutes', now() - interval '28 minutes',
 31.2001, 29.9187, now() + interval '45 minutes'),

-- 1006: package is IN the car -> cancel is not allowed
(1006, 1, 'receiver6@example.com', 'Nasr City, Cairo', 'New Cairo, Cairo',
 'medium', 2.9, TRUE, 320.0, 0,
 'picked_up', now() - interval '60 minutes', now() - interval '57 minutes',
 31.2156, 29.9553, now() + interval '30 minutes'),

-- 1007: car is on the road to the receiver
(1007, 3, 'receiver7@example.com', 'Nasr City, Cairo', 'Maadi, Cairo',
 'large', 2.7, FALSE, 372.0, 0,
 'in_transit', now() - interval '90 minutes', now() - interval '87 minutes',
 31.1000, 29.7500, now() + interval '25 minutes'),

-- 1008: car reached the destination, waiting for the receiver's OTP
(1008, 3, 'receiver8@example.com', 'Mokattam, Cairo', 'Maadi, Cairo',
 'small', 1.0, FALSE, 178.0, 0,
 'arrived', now() - interval '120 minutes', now() - interval '117 minutes',
 31.2333, 29.9667, now()),

-- 1009: delivered yesterday
(1009, 2, 'receiver9@example.com', '6th of October, Giza', 'Nasr City, Cairo',
 'medium', 3.0, FALSE, 271.2, 0,
 'delivered', now() - interval '1 day', now() - interval '1 day' + interval '3 minutes',
 31.2156, 29.9553, NULL),

-- 1010: cancelled AFTER the first 15 minutes -> the 50 EGP fee was charged
(1010, 1, 'receiver10@example.com', 'Nasr City, Cairo', 'Zamalek, Cairo',
 'small', 2.5, FALSE, 382.6, 50,
 'cancelled', now() - interval '3 hours', now() - interval '178 minutes', NULL, NULL, NULL),

-- 1011: rejected because the photo showed a person
(1011, 3, 'receiver11@example.com', 'Nasr City, Cairo', 'Maadi, Cairo',
 'medium', 2.0, FALSE, 357.0, 0,
 'rejected', now() - interval '2 hours', NULL, NULL, NULL, NULL),

-- 1012: the receiver did not take it, package is going back to the sender
(1012, 2, 'receiver12@example.com', '6th of October, Giza', 'New Cairo, Cairo',
 'medium', 1.8, FALSE, 326.0, 0,
 'returning', now() - interval '5 hours', now() - interval '297 minutes',
 31.1800, 29.8800, now() + interval '35 minutes'),

-- 1013: back with the sender
(1013, 1, 'receiver13@example.com', 'Nasr City, Cairo', 'Mokattam, Cairo',
 'small', 1.2, FALSE, 250.8, 0,
 'returned', now() - interval '2 days', now() - interval '2 days' + interval '4 minutes',
 31.2156, 29.9553, NULL);

-- Tell the number-counter to continue after 1013, so the next real order
-- gets 1014 (we gave the IDs by hand above, so the counter did not move).
SELECT setval(pg_get_serial_sequence('orders', 'order_id'), 1013);
SELECT setval(pg_get_serial_sequence('users', 'user_id'), 4);


-- Order 1002 is waiting for an admin: the 10-minute review started 3 minutes ago,
-- and its photo is saved so the admin can look at it. 1011 was rejected by an admin.
UPDATE orders SET review_started_at = now() - interval '3 minutes' WHERE order_id = 1002;
UPDATE orders SET reject_reason = 'person', reject_note = 'A person is visible in the photo' WHERE order_id = 1011;
UPDATE orders SET first_trip_discount = FALSE;
-- The receiver's OTP email goes out when the 15-minute window after confirmation is over. For the orders whose
-- window is already over we pretend it was sent, so the server does not email them all when it starts.
UPDATE orders SET receiver_notified_at = confirmed_at + interval '15 minutes'
 WHERE confirmed_at IS NOT NULL AND confirmed_at + interval '15 minutes' < now();
INSERT INTO order_photos (order_id, image, mime, label, attempts)
VALUES (1002, convert_to('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320"><rect width="480" height="320" fill="#2a3723"/><rect x="150" y="90" width="180" height="140" rx="10" fill="#dcbc98"/><rect x="150" y="90" width="180" height="34" rx="10" fill="#c9a77f"/><rect x="225" y="90" width="30" height="140" fill="#b9bba8" opacity=".7"/><text x="240" y="285" font-size="18" text-anchor="middle" fill="#e8e5dd" font-family="sans-serif">sample photo</text></svg>', 'UTF8'),
        'image/svg+xml', 'unclear 55%', 3);


-- ---------------------------------------------------------------------------
-- The diary (status_history). Each line = (order, status, minutes after the
-- order was created). The time is worked out from created_at.
-- ---------------------------------------------------------------------------
INSERT INTO status_history (order_id, status, changed_at)
SELECT o.order_id, v.status::order_status, o.created_at + v.mins * interval '1 minute'
FROM (VALUES
    (1001, 'created', 0),

    (1002, 'created', 0), (1002, 'photo_review', 1),

    (1003, 'created', 0), (1003, 'confirmed', 3),

    (1004, 'created', 0), (1004, 'confirmed', 5),

    (1005, 'created', 0), (1005, 'confirmed', 2), (1005, 'heading_to_pickup', 4),

    (1006, 'created', 0), (1006, 'confirmed', 3), (1006, 'heading_to_pickup', 5),
    (1006, 'picked_up', 15),

    (1007, 'created', 0), (1007, 'confirmed', 3), (1007, 'heading_to_pickup', 5),
    (1007, 'picked_up', 20), (1007, 'in_transit', 22),

    (1008, 'created', 0), (1008, 'confirmed', 3), (1008, 'heading_to_pickup', 5),
    (1008, 'picked_up', 15), (1008, 'in_transit', 17), (1008, 'arrived', 60),

    (1009, 'created', 0), (1009, 'confirmed', 3), (1009, 'heading_to_pickup', 5),
    (1009, 'picked_up', 15), (1009, 'in_transit', 17), (1009, 'arrived', 45),
    (1009, 'delivered', 50),

    (1010, 'created', 0), (1010, 'confirmed', 2), (1010, 'cancelled', 70),

    (1011, 'created', 0), (1011, 'photo_review', 1), (1011, 'rejected', 20),

    (1012, 'created', 0), (1012, 'confirmed', 3), (1012, 'heading_to_pickup', 5),
    (1012, 'picked_up', 15), (1012, 'in_transit', 17), (1012, 'arrived', 40),
    (1012, 'returning', 55),

    (1013, 'created', 0), (1013, 'confirmed', 4), (1013, 'heading_to_pickup', 6),
    (1013, 'picked_up', 16), (1013, 'in_transit', 18), (1013, 'arrived', 50),
    (1013, 'returning', 65), (1013, 'returned', 120)
) AS v(order_id, status, mins)
JOIN orders o ON o.order_id = v.order_id;


-- ---------------------------------------------------------------------------
-- Fake results from the image check (YOLO).
-- ---------------------------------------------------------------------------
INSERT INTO photo_checks (order_id, result, reason, checked_at)
SELECT o.order_id, v.result::photo_result, v.reason, o.created_at + interval '30 seconds'
FROM (VALUES
    (1003, 'approved',      NULL),
    (1002, 'manual_review', 'object not clear, a person must check'),
    (1011, 'rejected',      'person detected in the photo')
) AS v(order_id, result, reason)
JOIN orders o ON o.order_id = v.order_id;


-- Turn the triggers back on. From now on the robots work for every change.
SET session_replication_role = DEFAULT;

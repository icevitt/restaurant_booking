-- =====================================================================
--  Демо-дані. Дати бронювань рахуються від CURRENT_DATE,
--  тому на сторінці «Сьогодні» завжди буде що показати.
-- =====================================================================

INSERT INTO zones (name, description) VALUES
    ('Основний зал', 'Класичний зал із приглушеним світлом'),
    ('Тераса',       'Літня тераса з видом на парк'),
    ('VIP',          'Окремі кімнати для великих компаній і святкувань'),
    ('Біля вікна',   'Столики з панорамним видом на вулицю');

INSERT INTO restaurant_tables (zone_id, number, seats, is_active)
SELECT z.id, v.num, v.seats, v.active
FROM (VALUES
    ('Основний зал', 1,  2, TRUE),
    ('Основний зал', 2,  2, TRUE),
    ('Основний зал', 3,  4, TRUE),
    ('Основний зал', 4,  6, TRUE),
    ('Тераса',       5,  4, TRUE),
    ('Тераса',       6,  4, TRUE),
    ('VIP',          7,  6, TRUE),
    ('VIP',          8, 10, TRUE),
    ('Біля вікна',   9,  2, TRUE),
    ('Біля вікна',  10,  4, FALSE)   -- тимчасово не працює
) AS v(zone_name, num, seats, active)
JOIN zones z ON z.name = v.zone_name;

INSERT INTO customers (full_name, phone, email) VALUES
    ('Олена Коваленко',    '+380501112233', 'olena.kovalenko@example.com'),
    ('Андрій Шевченко',    '+380672223344', 'andriy.shevchenko@example.com'),
    ('Марія Бондаренко',   '+380933334455', NULL),
    ('Іван Мельник',       '+380504445566', 'ivan.melnyk@example.com'),
    ('Софія Ткаченко',     '+380675556677', 'sofia.tkachenko@example.com'),
    ('Дмитро Кравченко',   '+380936667788', NULL),
    ('Ірина Олійник',      '+380507778899', 'iryna.oliynyk@example.com'),
    ('Тарас Лисенко',      '+380678889900', NULL);

INSERT INTO reservations
    (table_id, customer_id, reservation_date, start_time, end_time, guests_count, status, comment)
SELECT t.id, c.id, CURRENT_DATE + v.day_offset, v.st::time, v.en::time, v.guests, v.status, v.cmt
FROM (VALUES
    (1, '+380501112233',  0, '18:00', '20:00',  2, 'confirmed', 'Річниця, потрібна свічка'),
    (3, '+380672223344',  0, '19:00', '21:00',  4, 'new',       NULL),
    (5, '+380933334455',  0, '13:00', '15:00',  3, 'completed', 'Обід'),
    (8, '+380504445566',  1, '20:00', '23:00', 10, 'confirmed', 'День народження, торт з собою'),
    (4, '+380675556677',  1, '18:30', '20:30',  5, 'new',       NULL),
    (2, '+380936667788',  2, '12:00', '13:30',  2, 'cancelled', 'Гість передумав'),
    (7, '+380507778899',  3, '19:00', '22:00',  6, 'confirmed', 'Ділова вечеря'),
    (9, '+380678889900',  3, '17:00', '18:30',  2, 'new',       NULL),
    (6, '+380501112233',  5, '14:00', '16:00',  4, 'new',       'Столик на терасі, якщо без дощу'),
    (3, '+380672223344', -3, '19:00', '21:00',  4, 'completed', NULL)
) AS v(tnum, phone, day_offset, st, en, guests, status, cmt)
JOIN restaurant_tables t ON t.number = v.tnum
JOIN customers c         ON c.phone  = v.phone;
-- =====================================================================
--  Кафе «Затишок», бронювання столиків: схема бази даних (PostgreSQL)
--  Файл можна запускати повторно: він спочатку видаляє старі об'єкти.
-- =====================================================================

DROP TABLE IF EXISTS reservation_log CASCADE;
DROP TABLE IF EXISTS reservations CASCADE;
DROP TABLE IF EXISTS restaurant_tables CASCADE;
DROP TABLE IF EXISTS customers CASCADE;
DROP TABLE IF EXISTS zones CASCADE;
DROP FUNCTION IF EXISTS is_table_available(INT, DATE, TIME, TIME, INT) CASCADE;
DROP FUNCTION IF EXISTS set_updated_at() CASCADE;
DROP FUNCTION IF EXISTS log_reservation() CASCADE;

-- ---------------------------------------------------------------------
--  1. Таблиці
-- ---------------------------------------------------------------------

-- Зони залу: основний зал, тераса, VIP ...
CREATE TABLE zones (
    id          SERIAL       PRIMARY KEY,
    name        VARCHAR(50)  NOT NULL UNIQUE,
    description TEXT
);

-- Столики (зв'язок 1:N із zones)
CREATE TABLE restaurant_tables (
    id        SERIAL   PRIMARY KEY,
    zone_id   INT      NOT NULL REFERENCES zones(id),
    number    INT      NOT NULL UNIQUE CHECK (number > 0),
    seats     INT      NOT NULL CHECK (seats > 0),
    is_active BOOLEAN  NOT NULL DEFAULT TRUE
);

-- Гості
CREATE TABLE customers (
    id        SERIAL        PRIMARY KEY,
    full_name VARCHAR(100)  NOT NULL,
    phone     VARCHAR(20)   NOT NULL UNIQUE,
    email     VARCHAR(100)
);

-- Бронювання (зв'язує столик і гостя)
CREATE TABLE reservations (
    id               SERIAL       PRIMARY KEY,
    table_id         INT          NOT NULL REFERENCES restaurant_tables(id),
    customer_id      INT          NOT NULL REFERENCES customers(id),
    reservation_date DATE         NOT NULL,
    start_time       TIME         NOT NULL,
    end_time         TIME         NOT NULL,
    guests_count     INT          NOT NULL CHECK (guests_count > 0),
    status           VARCHAR(20)  NOT NULL DEFAULT 'new'
                     CHECK (status IN ('new', 'confirmed', 'cancelled', 'completed')),
    comment          TEXT,
    created_at       TIMESTAMP    NOT NULL DEFAULT now(),
    updated_at       TIMESTAMP    NOT NULL DEFAULT now(),
    CHECK (end_time > start_time)
);

CREATE INDEX idx_reservations_table_date ON reservations (table_id, reservation_date);
CREATE INDEX idx_reservations_customer   ON reservations (customer_id);

-- Журнал дій. Зовнішнього ключа на reservations НЕМАЄ навмисно:
-- записи журналу мають лишатися навіть після видалення бронювання.
CREATE TABLE reservation_log (
    id             SERIAL       PRIMARY KEY,
    reservation_id INT,
    action         VARCHAR(30)  NOT NULL,
    old_status     VARCHAR(20),
    new_status     VARCHAR(20),
    details        TEXT,
    changed_at     TIMESTAMP    NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
--  2. Функція: чи вільний столик у цей час?
--     p_exclude_id - id бронювання, яке не враховуємо (потрібно при редагуванні)
-- ---------------------------------------------------------------------
CREATE FUNCTION is_table_available(
    p_table_id INT,
    p_date     DATE,
    p_start    TIME,
    p_end      TIME,
    p_exclude_id INT DEFAULT NULL
) RETURNS BOOLEAN AS $$
    SELECT
        EXISTS (SELECT 1 FROM restaurant_tables
                WHERE id = p_table_id AND is_active)
        AND NOT EXISTS (
            SELECT 1
            FROM reservations r
            WHERE r.table_id = p_table_id
              AND r.reservation_date = p_date
              AND r.status <> 'cancelled'
              AND r.start_time < p_end          -- інтервали перетинаються
              AND r.end_time   > p_start
              AND (p_exclude_id IS NULL OR r.id <> p_exclude_id)
        );
$$ LANGUAGE sql STABLE;

-- ---------------------------------------------------------------------
--  3. Тригер 1: автоматичне оновлення updated_at
-- ---------------------------------------------------------------------
CREATE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_reservations_updated
BEFORE UPDATE ON reservations
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------------
--  4. Тригер 2: журнал змін бронювань
-- ---------------------------------------------------------------------
CREATE FUNCTION log_reservation() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO reservation_log (reservation_id, action, new_status, details)
        VALUES (NEW.id, 'created', NEW.status,
                format('Столик №%s, %s, %s-%s, кількість гостей: %s',
                       (SELECT number FROM restaurant_tables WHERE id = NEW.table_id), NEW.reservation_date,
                       to_char(NEW.start_time, 'HH24:MI'),
                       to_char(NEW.end_time,   'HH24:MI'),
                       NEW.guests_count));

    ELSIF TG_OP = 'UPDATE' THEN
        IF OLD.status IS DISTINCT FROM NEW.status THEN
            INSERT INTO reservation_log (reservation_id, action, old_status, new_status)
            VALUES (NEW.id, 'status_changed', OLD.status, NEW.status);
        ELSIF (OLD.table_id, OLD.reservation_date, OLD.start_time, OLD.end_time, OLD.guests_count)
              IS DISTINCT FROM
              (NEW.table_id, NEW.reservation_date, NEW.start_time, NEW.end_time, NEW.guests_count) THEN
            INSERT INTO reservation_log (reservation_id, action, old_status, new_status, details)
            VALUES (NEW.id, 'updated', OLD.status, NEW.status,
                    format('Столик №%s, %s, %s-%s, кількість гостей: %s',
                           (SELECT number FROM restaurant_tables WHERE id = NEW.table_id), NEW.reservation_date,
                           to_char(NEW.start_time, 'HH24:MI'),
                           to_char(NEW.end_time,   'HH24:MI'),
                           NEW.guests_count));
        END IF;

    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO reservation_log (reservation_id, action, old_status, details)
        VALUES (OLD.id, 'deleted', OLD.status,
                format('Було: столик №%s, %s, %s-%s',
                       (SELECT number FROM restaurant_tables WHERE id = OLD.table_id), OLD.reservation_date,
                       to_char(OLD.start_time, 'HH24:MI'),
                       to_char(OLD.end_time,   'HH24:MI')));
    END IF;
    RETURN NULL;   -- для AFTER-тригера значення не важливе
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_reservations_log
AFTER INSERT OR UPDATE OR DELETE ON reservations
FOR EACH ROW EXECUTE FUNCTION log_reservation();
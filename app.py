"""Бронювання столиків у ресторані: Flask + PostgreSQL."""
from datetime import date

import psycopg2
from psycopg2 import errors
from flask import Flask, render_template, request, redirect, url_for, flash, abort

import config
import db

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.teardown_appcontext(db.close_db)

STATUSES = {
    "new":       ("Нове",         "primary"),
    "confirmed": ("Підтверджено", "success"),
    "cancelled": ("Скасовано",    "secondary"),
    "completed": ("Завершено",    "dark"),
}

ACTIONS = {
    "created":        "Створено",
    "updated":        "Змінено",
    "status_changed": "Зміна статусу",
    "deleted":        "Видалено",
}


# Глобальні змінні Jinja (доступні й у макросах, що підключаються через import)
CAFE_NAME = "Затишок"   # назва кафе: змінюється лише тут
app.jinja_env.globals.update(STATUSES=STATUSES, ACTIONS=ACTIONS, CAFE_NAME=CAFE_NAME)


@app.context_processor
def inject_today():
    return dict(today=date.today())


@app.template_filter("hm")
def fmt_time(value):
    return value.strftime("%H:%M") if value else ""


@app.template_filter("dmy")
def fmt_date(value):
    return value.strftime("%d.%m.%Y") if value else ""


@app.template_filter("dmyhms")
def fmt_datetime(value):
    return value.strftime("%d.%m.%Y %H:%M:%S") if value else ""


# Спільний SELECT для бронювань (з даними столика, зони та гостя)
RESERVATION_SELECT = """
    SELECT r.*, t.number AS table_number, t.seats, z.name AS zone_name,
           c.full_name, c.phone
    FROM reservations r
    JOIN restaurant_tables t ON t.id = r.table_id
    JOIN zones z             ON z.id = t.zone_id
    JOIN customers c         ON c.id = r.customer_id
"""


# =====================================================================
#  Головна сторінка
# =====================================================================
@app.route("/")
def index():
    stats = db.query_one("""
        SELECT (SELECT count(*) FROM zones)              AS zones,
               (SELECT count(*) FROM restaurant_tables)  AS tables,
               (SELECT count(*) FROM customers)          AS customers,
               (SELECT count(*) FROM reservations
                 WHERE reservation_date >= CURRENT_DATE
                   AND status IN ('new', 'confirmed'))   AS upcoming
    """)
    today_res = db.query_all(
        RESERVATION_SELECT + " WHERE r.reservation_date = CURRENT_DATE"
                             " ORDER BY r.start_time")
    last_log = db.query_all("SELECT * FROM reservation_log ORDER BY id DESC LIMIT 5")
    return render_template("index.html", stats=stats, today_res=today_res, last_log=last_log)


# =====================================================================
#  Зони
# =====================================================================
@app.route("/zones")
def zones_list():
    zones = db.query_all("""
        SELECT z.*, count(t.id) AS tables_count
        FROM zones z LEFT JOIN restaurant_tables t ON t.zone_id = z.id
        GROUP BY z.id ORDER BY z.name
    """)
    return render_template("zones/list.html", zones=zones)


@app.route("/zones/<int:zone_id>")
def zone_detail(zone_id):
    zone = db.query_one("SELECT * FROM zones WHERE id = %s", (zone_id,)) or abort(404)
    tables = db.query_all(
        "SELECT * FROM restaurant_tables WHERE zone_id = %s ORDER BY number", (zone_id,))
    return render_template("zones/detail.html", zone=zone, tables=tables)


@app.route("/zones/new", methods=["GET", "POST"])
def zone_new():
    if request.method == "POST":
        name = request.form["name"].strip()
        desc = request.form.get("description", "").strip() or None
        if not name:
            flash("Вкажіть назву зони.", "danger")
        else:
            try:
                row = db.execute(
                    "INSERT INTO zones (name, description) VALUES (%s, %s) RETURNING id",
                    (name, desc), returning=True)
                flash("Зону створено.", "success")
                return redirect(url_for("zone_detail", zone_id=row["id"]))
            except errors.UniqueViolation:
                flash("Зона з такою назвою вже існує.", "danger")
    return render_template("zones/form.html", zone=request.form, is_new=True)


@app.route("/zones/<int:zone_id>/edit", methods=["GET", "POST"])
def zone_edit(zone_id):
    zone = db.query_one("SELECT * FROM zones WHERE id = %s", (zone_id,)) or abort(404)
    if request.method == "POST":
        name = request.form["name"].strip()
        desc = request.form.get("description", "").strip() or None
        if not name:
            flash("Вкажіть назву зони.", "danger")
        else:
            try:
                db.execute("UPDATE zones SET name = %s, description = %s WHERE id = %s",
                           (name, desc, zone_id))
                flash("Зону оновлено.", "success")
                return redirect(url_for("zone_detail", zone_id=zone_id))
            except errors.UniqueViolation:
                flash("Зона з такою назвою вже існує.", "danger")
        zone = request.form
    return render_template("zones/form.html", zone=zone, is_new=False, zone_id=zone_id)


@app.route("/zones/<int:zone_id>/delete", methods=["POST"])
def zone_delete(zone_id):
    try:
        db.execute("DELETE FROM zones WHERE id = %s", (zone_id,))
        flash("Зону видалено.", "success")
    except errors.ForeignKeyViolation:
        flash("Не можна видалити зону, у якій є столики. Спочатку видаліть або перенесіть їх.",
              "danger")
        return redirect(url_for("zone_detail", zone_id=zone_id))
    return redirect(url_for("zones_list"))


# =====================================================================
#  Столики
# =====================================================================
@app.route("/tables")
def tables_list():
    tables = db.query_all("""
        SELECT t.*, z.name AS zone_name,
               (SELECT count(*) FROM reservations r
                 WHERE r.table_id = t.id AND r.reservation_date >= CURRENT_DATE
                   AND r.status IN ('new', 'confirmed')) AS upcoming
        FROM restaurant_tables t JOIN zones z ON z.id = t.zone_id
        ORDER BY t.number
    """)
    return render_template("tables/list.html", tables=tables)


@app.route("/tables/<int:table_id>")
def table_detail(table_id):
    table = db.query_one("""
        SELECT t.*, z.name AS zone_name
        FROM restaurant_tables t JOIN zones z ON z.id = t.zone_id
        WHERE t.id = %s""", (table_id,)) or abort(404)
    reservations = db.query_all(
        RESERVATION_SELECT + " WHERE r.table_id = %s"
                             " ORDER BY r.reservation_date DESC, r.start_time", (table_id,))
    return render_template("tables/detail.html", table=table, reservations=reservations)


def parse_table_form(form):
    try:
        zone_id = int(form["zone_id"])
        number = int(form["number"])
        seats = int(form["seats"])
    except (KeyError, ValueError):
        return None, "Заповніть усі поля числовими значеннями."
    if number <= 0 or seats <= 0:
        return None, "Номер і кількість місць мають бути більшими за 0."
    return (zone_id, number, seats, form.get("is_active") == "on"), None


@app.route("/tables/new", methods=["GET", "POST"])
def table_new():
    zones = db.query_all("SELECT id, name FROM zones ORDER BY name")
    form = request.form if request.method == "POST" else {
        "zone_id": request.args.get("zone_id", ""), "is_active": "on"}
    if request.method == "POST":
        values, err = parse_table_form(request.form)
        if err:
            flash(err, "danger")
        else:
            try:
                row = db.execute(
                    "INSERT INTO restaurant_tables (zone_id, number, seats, is_active)"
                    " VALUES (%s, %s, %s, %s) RETURNING id", values, returning=True)
                flash("Столик створено.", "success")
                return redirect(url_for("table_detail", table_id=row["id"]))
            except errors.UniqueViolation:
                flash("Столик з таким номером вже існує.", "danger")
    return render_template("tables/form.html", table=form, zones=zones, is_new=True)


@app.route("/tables/<int:table_id>/edit", methods=["GET", "POST"])
def table_edit(table_id):
    table = db.query_one("SELECT * FROM restaurant_tables WHERE id = %s", (table_id,)) or abort(404)
    zones = db.query_all("SELECT id, name FROM zones ORDER BY name")
    if request.method == "POST":
        values, err = parse_table_form(request.form)
        if err:
            flash(err, "danger")
        else:
            try:
                db.execute(
                    "UPDATE restaurant_tables SET zone_id = %s, number = %s, seats = %s,"
                    " is_active = %s WHERE id = %s", values + (table_id,))
                flash("Столик оновлено.", "success")
                return redirect(url_for("table_detail", table_id=table_id))
            except errors.UniqueViolation:
                flash("Столик з таким номером вже існує.", "danger")
        table = request.form
    else:
        table = dict(table, is_active="on" if table["is_active"] else "")
    return render_template("tables/form.html", table=table, zones=zones,
                           is_new=False, table_id=table_id)


@app.route("/tables/<int:table_id>/delete", methods=["POST"])
def table_delete(table_id):
    try:
        db.execute("DELETE FROM restaurant_tables WHERE id = %s", (table_id,))
        flash("Столик видалено.", "success")
    except errors.ForeignKeyViolation:
        flash("Не можна видалити столик, на який є бронювання. "
              "Можна зняти позначку «активний».", "danger")
        return redirect(url_for("table_detail", table_id=table_id))
    return redirect(url_for("tables_list"))


# =====================================================================
#  Гості
# =====================================================================
@app.route("/customers")
def customers_list():
    q = request.args.get("q", "").strip()
    sql = """
        SELECT c.*, count(r.id) AS visits
        FROM customers c LEFT JOIN reservations r ON r.customer_id = c.id
    """
    params = ()
    if q:
        sql += " WHERE c.full_name ILIKE %s OR c.phone ILIKE %s"
        params = (f"%{q}%", f"%{q}%")
    sql += " GROUP BY c.id ORDER BY c.full_name"
    return render_template("customers/list.html", customers=db.query_all(sql, params), q=q)


@app.route("/customers/<int:customer_id>")
def customer_detail(customer_id):
    customer = db.query_one("SELECT * FROM customers WHERE id = %s", (customer_id,)) or abort(404)
    reservations = db.query_all(
        RESERVATION_SELECT + " WHERE r.customer_id = %s"
                             " ORDER BY r.reservation_date DESC, r.start_time", (customer_id,))
    return render_template("customers/detail.html", customer=customer, reservations=reservations)


def parse_customer_form(form):
    name = form.get("full_name", "").strip()
    phone = form.get("phone", "").strip()
    email = form.get("email", "").strip() or None
    if not name or not phone:
        return None, "Ім'я та телефон обов'язкові."
    return (name, phone, email), None


@app.route("/customers/new", methods=["GET", "POST"])
def customer_new():
    if request.method == "POST":
        values, err = parse_customer_form(request.form)
        if err:
            flash(err, "danger")
        else:
            try:
                row = db.execute(
                    "INSERT INTO customers (full_name, phone, email) VALUES (%s, %s, %s)"
                    " RETURNING id", values, returning=True)
                flash("Гостя додано.", "success")
                return redirect(url_for("customer_detail", customer_id=row["id"]))
            except errors.UniqueViolation:
                flash("Гість із таким телефоном вже існує.", "danger")
    return render_template("customers/form.html", customer=request.form, is_new=True)


@app.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
def customer_edit(customer_id):
    customer = db.query_one("SELECT * FROM customers WHERE id = %s", (customer_id,)) or abort(404)
    if request.method == "POST":
        values, err = parse_customer_form(request.form)
        if err:
            flash(err, "danger")
        else:
            try:
                db.execute("UPDATE customers SET full_name = %s, phone = %s, email = %s"
                           " WHERE id = %s", values + (customer_id,))
                flash("Дані гостя оновлено.", "success")
                return redirect(url_for("customer_detail", customer_id=customer_id))
            except errors.UniqueViolation:
                flash("Гість із таким телефоном вже існує.", "danger")
        customer = request.form
    return render_template("customers/form.html", customer=customer, is_new=False,
                           customer_id=customer_id)


@app.route("/customers/<int:customer_id>/delete", methods=["POST"])
def customer_delete(customer_id):
    try:
        db.execute("DELETE FROM customers WHERE id = %s", (customer_id,))
        flash("Гостя видалено.", "success")
    except errors.ForeignKeyViolation:
        flash("Не можна видалити гостя, у якого є бронювання. Спочатку видаліть його бронювання.",
              "danger")
        return redirect(url_for("customer_detail", customer_id=customer_id))
    return redirect(url_for("customers_list"))


# =====================================================================
#  Бронювання
# =====================================================================
class BookingError(Exception):
    """Помилка бізнес-логіки: показуємо користувачу як повідомлення."""


def parse_booking_form(form):
    """Перевіряє поля форми бронювання й повертає словник із типізованими значеннями."""
    try:
        data = {
            "table_id": int(form.get("table_id", "")),
            "date": form.get("reservation_date", ""),
            "start": form.get("start_time", ""),
            "end": form.get("end_time", ""),
            "guests": int(form.get("guests_count", "")),
            "status": form.get("status", "new"),
            "comment": form.get("comment", "").strip() or None,
        }
    except ValueError:
        raise BookingError("Оберіть столик і вкажіть кількість гостей числом.")
    if not (data["date"] and data["start"] and data["end"]):
        raise BookingError("Вкажіть дату, час початку та час завершення.")
    if data["end"] <= data["start"]:
        raise BookingError("Час завершення має бути пізніше за час початку.")
    if data["guests"] <= 0:
        raise BookingError("Кількість гостей має бути більшою за 0.")
    if data["status"] not in STATUSES:
        raise BookingError("Невідомий статус.")
    return data


def lock_and_check_table(cur, data, exclude_id=None):
    """Блокує рядок столика (FOR UPDATE), щоб два одночасні бронювання не пройшли разом,
    і перевіряє місткість та вільність часу (функція PostgreSQL is_table_available)."""
    cur.execute("SELECT seats, is_active, number FROM restaurant_tables"
                " WHERE id = %s FOR UPDATE", (data["table_id"],))
    table = cur.fetchone()
    if table is None:
        raise BookingError("Такого столика не існує.")
    if not table["is_active"]:
        raise BookingError(f"Столик №{table['number']} зараз не працює.")
    if data["guests"] > table["seats"]:
        raise BookingError(
            f"За столиком №{table['number']} лише {table['seats']} місць, "
            f"а гостей: {data['guests']}.")
    if data["status"] == "cancelled":
        return  # скасоване бронювання час не займає
    cur.execute("SELECT is_table_available(%s, %s::date, %s::time, %s::time, %s) AS ok",
                (data["table_id"], data["date"], data["start"], data["end"], exclude_id))
    if not cur.fetchone()["ok"]:
        raise BookingError(
            f"Столик №{table['number']} уже зайнятий у цей час ({data['start']}–{data['end']}).")


def create_reservation(form):
    """ТРАНЗАКЦІЯ: (1) за потреби створити нового гостя, (2) заблокувати й перевірити столик,
    (3) створити бронювання. Якщо будь-який крок не вдався, робимо ROLLBACK, і нового гостя
    теж не буде збережено."""
    data = parse_booking_form(form)
    conn = db.get_db()
    new_customer = False
    try:
        with conn.cursor() as cur:                       # BEGIN (неявно)
            customer_id = form.get("customer_id") or None
            if customer_id is None:
                name = form.get("new_full_name", "").strip()
                phone = form.get("new_phone", "").strip()
                email = form.get("new_email", "").strip() or None
                if not name or not phone:
                    raise BookingError("Оберіть гостя зі списку або заповніть ім'я та телефон нового.")
                cur.execute("INSERT INTO customers (full_name, phone, email)"
                            " VALUES (%s, %s, %s) RETURNING id", (name, phone, email))
                customer_id = cur.fetchone()["id"]
                new_customer = True

            lock_and_check_table(cur, data)

            cur.execute("""
                INSERT INTO reservations (table_id, customer_id, reservation_date,
                       start_time, end_time, guests_count, status, comment)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
            """, (data["table_id"], customer_id, data["date"], data["start"], data["end"],
                  data["guests"], data["status"], data["comment"]))
            reservation_id = cur.fetchone()["id"]
        conn.commit()                                     # COMMIT
        return reservation_id
    except BookingError as e:
        conn.rollback()                                   # ROLLBACK
        suffix = " Транзакцію скасовано (ROLLBACK): нового гостя не збережено." if new_customer else ""
        raise BookingError(str(e) + suffix)
    except errors.UniqueViolation:
        conn.rollback()
        raise BookingError("Гість із таким телефоном вже існує: оберіть його зі списку.")
    except psycopg2.Error:
        conn.rollback()
        raise


def update_reservation(reservation_id, form):
    """Редагування в транзакції: блокування столика, перевірка, UPDATE."""
    data = parse_booking_form(form)
    customer_id = form.get("customer_id")
    if not customer_id:
        raise BookingError("Оберіть гостя.")
    conn = db.get_db()
    try:
        with conn.cursor() as cur:
            lock_and_check_table(cur, data, exclude_id=reservation_id)
            cur.execute("""
                UPDATE reservations
                   SET table_id = %s, customer_id = %s, reservation_date = %s,
                       start_time = %s, end_time = %s, guests_count = %s,
                       status = %s, comment = %s
                 WHERE id = %s
            """, (data["table_id"], customer_id, data["date"], data["start"], data["end"],
                  data["guests"], data["status"], data["comment"], reservation_id))
        conn.commit()
    except BookingError:
        conn.rollback()
        raise
    except psycopg2.Error:
        conn.rollback()
        raise


def booking_form_context():
    tables = db.query_all("""
        SELECT t.id, t.number, t.seats, t.is_active, z.name AS zone_name
        FROM restaurant_tables t JOIN zones z ON z.id = t.zone_id
        ORDER BY t.number""")
    customers = db.query_all("SELECT id, full_name, phone FROM customers ORDER BY full_name")
    return dict(tables=tables, customers=customers)


@app.route("/reservations")
def reservations_list():
    day = request.args.get("date", "")
    status = request.args.get("status", "")
    where, params = [], []
    if day:
        where.append("r.reservation_date = %s")
        params.append(day)
    if status in STATUSES:
        where.append("r.status = %s")
        params.append(status)
    sql = RESERVATION_SELECT
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY r.reservation_date DESC, r.start_time"
    return render_template("reservations/list.html",
                           reservations=db.query_all(sql, tuple(params)),
                           f_date=day, f_status=status)


@app.route("/reservations/<int:reservation_id>")
def reservation_detail(reservation_id):
    r = db.query_one(RESERVATION_SELECT + " WHERE r.id = %s", (reservation_id,)) or abort(404)
    log = db.query_all(
        "SELECT * FROM reservation_log WHERE reservation_id = %s ORDER BY id DESC",
        (reservation_id,))
    return render_template("reservations/detail.html", r=r, log=log)


@app.route("/reservations/new", methods=["GET", "POST"])
def reservation_new():
    form = {"status": "new", "table_id": request.args.get("table_id", ""),
            "customer_id": request.args.get("customer_id", ""),
            "reservation_date": date.today().isoformat()}
    if request.method == "POST":
        form = request.form
        try:
            rid = create_reservation(request.form)
            flash("Бронювання створено.", "success")
            return redirect(url_for("reservation_detail", reservation_id=rid))
        except BookingError as e:
            flash(str(e), "danger")
    return render_template("reservations/form.html", r=form, is_new=True, **booking_form_context())


@app.route("/reservations/<int:reservation_id>/edit", methods=["GET", "POST"])
def reservation_edit(reservation_id):
    r = db.query_one("SELECT * FROM reservations WHERE id = %s", (reservation_id,)) or abort(404)
    if request.method == "POST":
        r = request.form
        try:
            update_reservation(reservation_id, request.form)
            flash("Бронювання оновлено.", "success")
            return redirect(url_for("reservation_detail", reservation_id=reservation_id))
        except BookingError as e:
            flash(str(e), "danger")
    else:
        r = dict(r, reservation_date=r["reservation_date"].isoformat(),
                 start_time=r["start_time"].strftime("%H:%M"),
                 end_time=r["end_time"].strftime("%H:%M"))
    return render_template("reservations/form.html", r=r, is_new=False,
                           reservation_id=reservation_id, **booking_form_context())


@app.route("/reservations/<int:reservation_id>/status", methods=["POST"])
def reservation_status(reservation_id):
    """Швидка зміна статусу (підтвердити / скасувати / завершити)."""
    new_status = request.form.get("status")
    if new_status not in STATUSES:
        abort(400)
    r = db.query_one("SELECT * FROM reservations WHERE id = %s", (reservation_id,)) or abort(404)
    form = {
        "table_id": r["table_id"], "reservation_date": r["reservation_date"].isoformat(),
        "start_time": r["start_time"].strftime("%H:%M"), "end_time": r["end_time"].strftime("%H:%M"),
        "guests_count": r["guests_count"], "status": new_status,
        "comment": r["comment"] or "", "customer_id": r["customer_id"],
    }
    try:
        update_reservation(reservation_id, form)
        flash(f"Статус змінено: {STATUSES[new_status][0]}.", "success")
    except BookingError as e:
        flash(str(e), "danger")
    return redirect(request.referrer or url_for("reservation_detail", reservation_id=reservation_id))


@app.route("/reservations/<int:reservation_id>/delete", methods=["POST"])
def reservation_delete(reservation_id):
    db.execute("DELETE FROM reservations WHERE id = %s", (reservation_id,))
    flash("Бронювання видалено. Запис про це збережено в журналі.", "success")
    return redirect(url_for("reservations_list"))


# =====================================================================
#  Журнал (заповнюється тригером)
# =====================================================================
@app.route("/log")
def log_list():
    rows = db.query_all("""
        SELECT l.*, c.full_name, t.number AS table_number
        FROM reservation_log l
        LEFT JOIN reservations r       ON r.id = l.reservation_id
        LEFT JOIN customers c          ON c.id = r.customer_id
        LEFT JOIN restaurant_tables t  ON t.id = r.table_id
        ORDER BY l.id DESC LIMIT 200
    """)
    return render_template("log.html", rows=rows)


@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(psycopg2.OperationalError)
def db_down(e):
    return render_template("db_error.html", error=str(e)), 500


if __name__ == "__main__":
    app.run(debug=True)
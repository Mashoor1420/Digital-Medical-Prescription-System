from flask import Blueprint, render_template, session, request, redirect
from database import get_connection
from datetime import date

medicalshop_bp = Blueprint("medicalshop", __name__)

# =====================================================
# MEDICAL SHOP SIGNUP
# =====================================================

@medicalshop_bp.route("/medicalshop/signup", methods=["GET", "POST"])
def medicalshop_signup():

    if request.method == "POST":

        shop_name = request.form["shop_name"]
        owner_name = request.form["owner_name"]
        phone = request.form["phone"]
        address = request.form["address"]
        city = request.form["city"]
        username = request.form["username"]
        password = request.form["password"]

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # Check whether username already exists

        cursor.execute("""
            SELECT shop_id
            FROM medical_shops
            WHERE username=%s
        """, (username,))

        existing_shop = cursor.fetchone()

        if existing_shop:

            cursor.close()
            conn.close()

            return "Username already exists. Please choose another username."

        # Create medical shop account

        cursor.execute("""
            INSERT INTO medical_shops
            (
                shop_name,
                owner_name,
                phone,
                address,
                city,
                username,
                password
            )
            VALUES
            (%s,%s,%s,%s,%s,%s,%s)
        """, (
            shop_name,
            owner_name,
            phone,
            address,
            city,
            username,
            password
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect("/")

    return render_template(
        "medicalshop/signup.html"
    )


# =====================================================
# DASHBOARD
# =====================================================

@medicalshop_bp.route("/medicalshop/dashboard")
def medicalshop_dashboard():

    if session.get("role") != "Medical Shop":
        return "Unauthorized", 403

    shop = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Recent activity of this medical shop
    cursor.execute("""
        SELECT

            h.history_id,
            h.dispensed_date,

            p.prescription_id,

            pt.patient_name,

            pm.medicine_name

        FROM medicine_dispense_history h

        JOIN prescription_medicines pm
            ON h.medicine_id = pm.medicine_id

        JOIN prescriptions p
            ON pm.prescription_id = p.prescription_id

        JOIN patients pt
            ON p.patient_id = pt.patient_id

        WHERE h.shop_id=%s

        ORDER BY
            h.history_id DESC

        LIMIT 5

    """,(shop["shop_id"],))

    recent_history = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(

        "medicalshop/dashboard.html",

        shop=shop,

        recent_history=recent_history

    )

# =====================================================
# PENDING PRESCRIPTIONS
# =====================================================

@medicalshop_bp.route("/medicalshop/find-prescriptions", methods=["GET", "POST"])
def find_prescriptions():

    if session.get("role") != "Medical Shop":
        return "Unauthorized", 403

    shop = session["user"]

    prescriptions = []
    patient = None
    patient_id = ""

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        patient_id = request.form["patient_id"]

        # Check whether patient exists
        cursor.execute("""
            SELECT
                patient_id,
                patient_name,
                phone
            FROM patients
            WHERE patient_id=%s
        """, (patient_id,))

        patient = cursor.fetchone()

        # If patient exists, load only active prescriptions
        if patient:
            cursor.execute("""
                           SELECT p.prescription_id,

                                  pt.patient_name,

                                  d.doctor_name,

                                  p.prescription_date,

                                  p.status

                           FROM prescriptions p

                                    JOIN doctors d
                                         ON p.doctor_id = d.doctor_id

                                    JOIN patients pt
                                         ON p.patient_id = pt.patient_id

                           WHERE p.patient_id = %s

                             AND p.status != 'Completed'

                           ORDER BY p.prescription_date DESC
                           """, (patient_id,))

            prescriptions = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "medicalshop/find_prescriptions.html",
        prescriptions=prescriptions,
        patient=patient,
        patient_id=patient_id,
        shop=shop,
        request=request
    )

# =====================================================
# DISPENSE MEDICINES
# =====================================================

@medicalshop_bp.route("/medicalshop/dispense/<int:prescription_id>", methods=["GET", "POST"])
def dispense_prescription(prescription_id):

    if session.get("role") != "Medical Shop":
        return "Unauthorized", 403

    shop = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        medicine_id = int(request.form["medicine_id"])
        dispense_qty = int(request.form["dispense_quantity"])

        cursor.execute("""
            SELECT *
            FROM prescription_medicines
            WHERE medicine_id=%s
        """, (medicine_id,))

        medicine = cursor.fetchone()
        # Check inventory of this medical shop

        cursor.execute("""
                       SELECT stock_quantity
                       FROM medicalshop_inventory
                       WHERE shop_id = %s
                         AND medicine_name = %s
                       """, (

                           shop["shop_id"],
                           medicine["medicine_name"]

                       ))

        inventory = cursor.fetchone()

        if inventory is None:
            cursor.close()
            conn.close()

            return "Medicine not found in shop inventory."

        available_stock = inventory["stock_quantity"]

        remaining = medicine["remaining_quantity"]

        # Cannot dispense more than remaining prescription quantity

        if dispense_qty > remaining:
            dispense_qty = remaining

        # Cannot dispense more than stock available

        if dispense_qty > available_stock:
            dispense_qty = available_stock

        new_dispensed = medicine["quantity_dispensed"] + dispense_qty
        new_remaining = remaining - dispense_qty

        # Medicine Status
        if new_remaining == 0:
            medicine_status = "Completed"

        elif new_dispensed > 0:
            medicine_status = "Partially Dispensed"

        else:
            medicine_status = "Pending"

        # Update medicine
        cursor.execute("""
            UPDATE prescription_medicines

            SET

                quantity_dispensed=%s,
                remaining_quantity=%s,
                status=%s

            WHERE medicine_id=%s
        """, (

            new_dispensed,
            new_remaining,
            medicine_status,
            medicine_id

        ))
        # Reduce shop inventory

        cursor.execute("""
                       UPDATE medicalshop_inventory

                       SET stock_quantity = stock_quantity - %s

                       WHERE shop_id = %s

                         AND medicine_name = %s
                       """, (

                           dispense_qty,

                           shop["shop_id"],

                           medicine["medicine_name"]

                       ))

        # Save history
        cursor.execute("""
            INSERT INTO medicine_dispense_history
            (
                medicine_id,
                shop_id,
                dispensed_quantity,
                dispensed_date
            )

            VALUES
            (%s,%s,%s,%s)
        """, (

            medicine_id,
            shop["shop_id"],
            dispense_qty,
            date.today()

        ))

        conn.commit()

        # ==========================================
        # Update Overall Prescription Status
        # ==========================================

        cursor.execute("""
            SELECT status
            FROM prescription_medicines
            WHERE prescription_id=%s
        """, (prescription_id,))

        statuses = [row["status"] for row in cursor.fetchall()]

        if all(status == "Completed" for status in statuses):

            prescription_status = "Completed"

        elif any(status == "Partially Dispensed" for status in statuses):

            prescription_status = "Partially Dispensed"

        else:

            prescription_status = "Pending"

        cursor.execute("""
            UPDATE prescriptions

            SET status=%s

            WHERE prescription_id=%s
        """, (

            prescription_status,
            prescription_id

        ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect(f"/medicalshop/dispense/{prescription_id}")

    # Load medicines

    cursor.execute("""
        SELECT

            pm.*,
            pt.patient_name

        FROM prescription_medicines pm

        JOIN prescriptions p

            ON pm.prescription_id = p.prescription_id

        JOIN patients pt

            ON p.patient_id = pt.patient_id

        WHERE pm.prescription_id=%s
    """, (prescription_id,))

    medicines = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "medicalshop/dispense.html",
        medicines=medicines,
        prescription_id=prescription_id,
        shop=shop
    )


# =====================================================
# DISPENSE HISTORY
# =====================================================

@medicalshop_bp.route("/medicalshop/history")
def dispense_history():

    if session.get("role") != "Medical Shop":
        return "Unauthorized", 403

    shop = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT

            h.history_id,
            h.dispensed_quantity,
            h.dispensed_date,

            pm.medicine_name,

            pt.patient_name

        FROM medicine_dispense_history h

        JOIN prescription_medicines pm

            ON h.medicine_id = pm.medicine_id

        JOIN prescriptions p

            ON pm.prescription_id = p.prescription_id

        JOIN patients pt

            ON p.patient_id = pt.patient_id

        WHERE h.shop_id=%s

        ORDER BY

            h.dispensed_date DESC,
            h.history_id DESC
    """, (shop["shop_id"],))

    history = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "medicalshop/history.html",
        history=history,
        shop=shop
    )
@medicalshop_bp.route("/medicalshop/scan")
def scan_qr():

    if session.get("role") != "Medical Shop":
        return "Unauthorized", 403

    shop = session["user"]

    return render_template(
        "medicalshop/scan_qr.html",
        shop=shop
    )
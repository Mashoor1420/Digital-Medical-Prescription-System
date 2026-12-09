from flask import Blueprint, render_template, session, request
from database import get_connection
from flask import send_file
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from io import BytesIO

patient_bp = Blueprint("patient", __name__)


@patient_bp.route("/patient/dashboard")
def patient_dashboard():

    if session.get("role") != "Patient":
        return "Unauthorized", 403

    patient = session["user"]

    conn = get_connection()
    cursor = conn.cursor()

    # Total prescriptions
    cursor.execute("""
        SELECT COUNT(*)
        FROM prescriptions
        WHERE patient_id=%s
    """, (patient["patient_id"],))

    prescription_count = cursor.fetchone()[0]

    # Completed medicines
    cursor.execute("""
        SELECT COUNT(*)
        FROM prescription_medicines pm
        JOIN prescriptions p
            ON pm.prescription_id=p.prescription_id
        WHERE p.patient_id=%s
        AND pm.status='Completed'
    """, (patient["patient_id"],))

    completed = cursor.fetchone()[0]

    # Pending medicines
    cursor.execute("""
        SELECT COUNT(*)
        FROM prescription_medicines pm
        JOIN prescriptions p
            ON pm.prescription_id=p.prescription_id
        WHERE p.patient_id=%s
        AND pm.status!='Completed'
    """, (patient["patient_id"],))

    pending = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return render_template(
        "patient/dashboard.html",
        patient=patient,
        prescription_count=prescription_count,
        completed=completed,
        pending=pending
    )
@patient_bp.route("/patient/prescriptions")
def my_prescriptions():

    if session.get("role") != "Patient":
        return "Unauthorized", 403

    patient = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            p.*,
            d.doctor_name
        FROM prescriptions p
        JOIN doctors d
            ON p.doctor_id = d.doctor_id
        WHERE p.patient_id=%s
        ORDER BY p.prescription_date DESC
    """, (patient["patient_id"],))

    prescriptions = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "patient/my_prescriptions.html",
        prescriptions=prescriptions,
        patient=patient
    )
@patient_bp.route("/patient/prescription/<int:prescription_id>")
def view_prescription(prescription_id):

    if session.get("role") != "Patient":
        return "Unauthorized", 403

    patient = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Prescription Details
    cursor.execute("""
        SELECT
            p.*,
            d.doctor_name
        FROM prescriptions p
        JOIN doctors d
            ON p.doctor_id = d.doctor_id
        WHERE p.prescription_id=%s
        AND p.patient_id=%s
    """, (prescription_id, patient["patient_id"]))

    prescription = cursor.fetchone()

    if prescription is None:
        cursor.close()
        conn.close()
        return "Prescription not found", 404

    # Medicines
    cursor.execute("""
        SELECT
            medicine_name,
            dosage,
            quantity_prescribed,
            quantity_dispensed,
            remaining_quantity,
            instructions,
            status
        FROM prescription_medicines
        WHERE prescription_id=%s
    """, (prescription_id,))

    medicines = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "patient/view_prescription.html",
        patient=patient,
        prescription=prescription,
        medicines=medicines
    )
@patient_bp.route("/patient/find-medicines/<int:prescription_id>", methods=["GET", "POST"])
def find_medicines(prescription_id):

    if session.get("role") != "Patient":
        return "Unauthorized", 403

    patient = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Prescription medicines

    cursor.execute("""
        SELECT medicine_name
        FROM prescription_medicines
        WHERE prescription_id=%s
    """, (prescription_id,))

    medicines = cursor.fetchall()

    # Cities

    cursor.execute("""
        SELECT DISTINCT city
        FROM medical_shops
        ORDER BY city
    """)

    cities = cursor.fetchall()

    shops = []

    if request.method == "POST":

        city = request.form["city"]

        cursor.execute("""
            SELECT *
            FROM medical_shops
            WHERE city=%s
        """, (city,))

        medical_shops = cursor.fetchall()

        for shop in medical_shops:

            # Entire inventory of this shop

            cursor.execute("""
                SELECT
                    medicine_name,
                    stock_quantity
                FROM medicalshop_inventory
                WHERE shop_id=%s
                AND stock_quantity > 0
            """, (shop["shop_id"],))

            inventory = cursor.fetchall()

            inventory_dict = {
                item["medicine_name"]: item["stock_quantity"]
                for item in inventory
            }

            available = []
            unavailable = []

            for medicine in medicines:

                medicine_name = medicine["medicine_name"]

                if medicine_name in inventory_dict:

                    available.append({

                        "name": medicine_name,

                        "stock": inventory_dict[medicine_name]

                    })

                else:

                    unavailable.append(medicine_name)

            shops.append({

                "shop": shop,

                "available": available,

                "unavailable": unavailable

            })

        # Sort by most medicines available

        shops.sort(
            key=lambda x: len(x["available"]),
            reverse=True
        )

    cursor.close()
    conn.close()

    return render_template(
        "patient/find_medicines.html",
        patient=patient,
        medicines=medicines,
        shops=shops,
        cities=cities
    )
@patient_bp.route("/patient/prescription/<int:prescription_id>/download")
def download_prescription(prescription_id):

    if session.get("role") != "Patient":
        return "Unauthorized", 403

    patient = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    # Verify prescription belongs to this patient
    cursor.execute("""
        SELECT
            p.*,
            d.doctor_name
        FROM prescriptions p
        JOIN doctors d
            ON p.doctor_id = d.doctor_id
        WHERE p.prescription_id=%s
        AND p.patient_id=%s
    """, (prescription_id, patient["patient_id"]))

    prescription = cursor.fetchone()

    if prescription is None:
        cursor.close()
        conn.close()
        return "Prescription not found", 404

    # Fetch medicines
    cursor.execute("""
        SELECT
            medicine_name,
            dosage,
            quantity_prescribed,
            quantity_dispensed,
            remaining_quantity,
            instructions,
            status
        FROM prescription_medicines
        WHERE prescription_id=%s
    """, (prescription_id,))

    medicines = cursor.fetchall()

    cursor.close()
    conn.close()

    # Create PDF
    buffer = BytesIO()

    doc = SimpleDocTemplate(buffer)

    styles = getSampleStyleSheet()

    elements = []

    elements.append(Paragraph("<b>DIGITAL MEDICAL PRESCRIPTION</b>", styles['Title']))
    elements.append(Paragraph("<br/>", styles['Normal']))

    elements.append(
        Paragraph(
            f"<b>Doctor:</b> {prescription['doctor_name']}",
            styles['Normal']
        )
    )

    elements.append(
        Paragraph(
            f"<b>Patient:</b> {patient['patient_name']}",
            styles['Normal']
        )
    )

    elements.append(
        Paragraph(
            f"<b>Date:</b> {prescription['prescription_date']}",
            styles['Normal']
        )
    )

    elements.append(
        Paragraph(
            f"<b>Diagnosis:</b> {prescription['diagnosis']}",
            styles['Normal']
        )
    )

    elements.append(Paragraph("<br/>", styles['Normal']))

    data = [[
        "Medicine",
        "Dosage",
        "Qty",
        "Dispensed",
        "Remaining",
        "Status"
    ]]

    for medicine in medicines:

        data.append([
            medicine["medicine_name"],
            medicine["dosage"],
            medicine["quantity_prescribed"],
            medicine["quantity_dispensed"],
            medicine["remaining_quantity"],
            medicine["status"]
        ])

    table = Table(data)

    table.setStyle(TableStyle([

        ('BACKGROUND',(0,0),(-1,0),colors.black),
        ('TEXTCOLOR',(0,0),(-1,0),colors.white),

        ('GRID',(0,0),(-1,-1),1,colors.grey),

        ('BACKGROUND',(0,1),(-1,-1),colors.beige),

        ('ALIGN',(0,0),(-1,-1),'CENTER'),

        ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),

        ('BOTTOMPADDING',(0,0),(-1,0),10),

    ]))

    elements.append(table)

    doc.build(elements)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Prescription_{prescription_id}.pdf",
        mimetype="application/pdf"
    )
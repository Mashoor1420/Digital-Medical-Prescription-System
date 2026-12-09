from flask import Blueprint, render_template, session, request, redirect
from database import get_connection
from flask import send_file
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
import io
import qrcode
import os




doctor_bp = Blueprint("doctor", __name__)


# ======================================================
# DOCTOR DASHBOARD
# ======================================================

@doctor_bp.route("/doctor/dashboard")
def doctor_dashboard():

    if session.get("role") != "Doctor":
        return "Unauthorized", 403

    doctor = session["user"]

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM patients")
    patient_count = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM prescriptions WHERE doctor_id=%s",
        (doctor["doctor_id"],)
    )
    prescription_count = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM prescriptions
        WHERE doctor_id=%s
        AND status='Pending'
    """, (doctor["doctor_id"],))

    pending_count = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return render_template(
        "doctor/dashboard.html",
        doctor=doctor,
        patient_count=patient_count,
        prescription_count=prescription_count,
        pending_count=pending_count
    )


# ======================================================
# CREATE PRESCRIPTION
# ======================================================

@doctor_bp.route("/doctor/create-prescription", methods=["GET", "POST"])
def create_prescription():

    if session.get("role") != "Doctor":
        return "Unauthorized", 403

    doctor = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        # -----------------------------
        # Save Prescription
        # -----------------------------

        cursor.execute("""
            INSERT INTO prescriptions
            (
                doctor_id,
                patient_id,
                diagnosis,
                instructions,
                prescription_date,
                status
            )
            VALUES
            (%s,%s,%s,%s,%s,%s)
        """, (

            doctor["doctor_id"],
            request.form["patient_id"],
            request.form["diagnosis"],
            request.form["instructions"],
            request.form["prescription_date"],
            "Pending"

        ))

        conn.commit()

        prescription_id = cursor.lastrowid

        # -----------------------------------
        # Generate QR Code
        # -----------------------------------

        qr_folder = "static/qr_codes"

        if not os.path.exists(qr_folder):
            os.makedirs(qr_folder)

        qr_data = f"http://127.0.0.1:5000/medicalshop/dispense/{prescription_id}"

        img = qrcode.make(qr_data)

        qr_filename = f"{prescription_id}.png"

        qr_path = os.path.join(qr_folder, qr_filename)

        img.save(qr_path)

        # Save QR path in database
        cursor.execute("""
                       UPDATE prescriptions
                       SET qr_code=%s
                       WHERE prescription_id = %s
                       """, (
                           qr_path,
                           prescription_id
                       ))

        conn.commit()

        # -----------------------------
        # Save Medicines
        # -----------------------------

        medicine_names = request.form.getlist("medicine_name[]")
        dosages = request.form.getlist("dosage[]")
        quantities = request.form.getlist("quantity[]")
        medicine_instructions = request.form.getlist("medicine_instruction[]")

        for i in range(len(medicine_names)):

            cursor.execute("""
                INSERT INTO prescription_medicines
                (
                    prescription_id,
                    medicine_name,
                    dosage,
                    quantity_prescribed,
                    quantity_dispensed,
                    remaining_quantity,
                    instructions,
                    status
                )
                VALUES
                (%s,%s,%s,%s,%s,%s,%s,%s)
            """, (

                prescription_id,
                medicine_names[i],
                dosages[i],
                int(quantities[i]),
                0,
                int(quantities[i]),
                medicine_instructions[i],
                "Pending"

            ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect("/doctor/prescriptions")

    cursor.execute("""
        SELECT
            patient_id,
            patient_name
        FROM patients
        ORDER BY patient_name
    """)

    patients = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "doctor/create_prescription.html",
        patients=patients,
        doctor=doctor
    )


# ======================================================
# MY PRESCRIPTIONS
# ======================================================

@doctor_bp.route("/doctor/prescriptions")
def my_prescriptions():

    if session.get("role") != "Doctor":
        return "Unauthorized", 403

    doctor = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            p.*,
            pt.patient_name
        FROM prescriptions p
        INNER JOIN patients pt
            ON p.patient_id = pt.patient_id
        WHERE p.doctor_id=%s
        ORDER BY p.prescription_date DESC
    """, (doctor["doctor_id"],))

    prescriptions = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "doctor/my_prescriptions.html",
        prescriptions=prescriptions,
        doctor=doctor
    )


# ======================================================
# VIEW PRESCRIPTION
# ======================================================

@doctor_bp.route("/doctor/prescription/<int:id>")
def view_prescription(id):

    if session.get("role") != "Doctor":
        return "Unauthorized", 403

    doctor = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            p.*,
            pt.patient_name
        FROM prescriptions p
        INNER JOIN patients pt
            ON p.patient_id = pt.patient_id
        WHERE p.prescription_id=%s
        AND p.doctor_id=%s
    """, (id, doctor["doctor_id"]))

    prescription = cursor.fetchone()

    if prescription is None:
        cursor.close()
        conn.close()
        return "Prescription not found", 404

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
    """, (id,))

    medicines = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "doctor/view_prescription.html",
        prescription=prescription,
        medicines=medicines,
        doctor=doctor
    )
@doctor_bp.route("/doctor/prescription/<int:id>/download")
def download_prescription(id):

    if session.get("role") != "Doctor":
        return "Unauthorized", 403

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            p.*,
            pt.patient_name,
            pt.age,
            pt.gender,
            d.doctor_name
        FROM prescriptions p
        JOIN patients pt
            ON p.patient_id = pt.patient_id
        JOIN doctors d
            ON p.doctor_id = d.doctor_id
        WHERE p.prescription_id=%s
    """, (id,))

    prescription = cursor.fetchone()

    cursor.execute("""
        SELECT
            medicine_name,
            dosage,
            quantity_prescribed,
            instructions
        FROM prescription_medicines
        WHERE prescription_id=%s
    """, (id,))

    medicines = cursor.fetchall()

    cursor.close()
    conn.close()

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(buffer)

    styles = getSampleStyleSheet()

    elements = []

    elements.append(
        Paragraph("<b>Digital Medical Prescription</b>", styles["Title"])
    )

    elements.append(
        Paragraph(f"<b>Doctor:</b> {prescription['doctor_name']}", styles["Normal"])
    )

    elements.append(
        Paragraph(f"<b>Patient:</b> {prescription['patient_name']}", styles["Normal"])
    )

    elements.append(
        Paragraph(f"<b>Age:</b> {prescription['age']}", styles["Normal"])
    )

    elements.append(
        Paragraph(f"<b>Gender:</b> {prescription['gender']}", styles["Normal"])
    )

    elements.append(
        Paragraph(f"<b>Date:</b> {prescription['prescription_date']}", styles["Normal"])
    )

    elements.append(
        Paragraph(f"<b>Diagnosis:</b> {prescription['diagnosis']}", styles["Normal"])
    )

    elements.append(
        Paragraph(f"<b>Instructions:</b> {prescription['instructions']}", styles["Normal"])
    )

    elements.append(Paragraph("<br/>", styles["Normal"]))

    data = [["Medicine", "Dosage", "Quantity", "Instructions"]]

    for m in medicines:

        data.append([
            m["medicine_name"],
            m["dosage"],
            str(m["quantity_prescribed"]),
            m["instructions"]
        ])

    table = Table(data, colWidths=[2*inch, 1.2*inch, 1*inch, 2.5*inch])

    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.darkblue),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), 1, colors.black),
        ("BACKGROUND", (0,1), (-1,-1), colors.beige),
        ("BOTTOMPADDING", (0,0), (-1,0), 10),
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
    ]))

    elements.append(table)

    doc.build(elements)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Prescription_{id}.pdf",
        mimetype="application/pdf"
    )
@doctor_bp.route("/doctor/patients")
def doctor_patients():

    if session.get("role") != "Doctor":
        return "Unauthorized", 403

    doctor = session["user"]

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT DISTINCT
            pt.patient_id,
            pt.patient_name,
            pt.age,
            pt.gender,
            pt.phone
        FROM patients pt
        JOIN prescriptions p
            ON pt.patient_id = p.patient_id
        WHERE p.doctor_id=%s
        ORDER BY pt.patient_name
    """, (doctor["doctor_id"],))

    patients = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "doctor/patients.html",
        patients=patients,
        doctor=doctor
    )
# ======================================================
# ADD PATIENT
# ======================================================


@doctor_bp.route("/doctor/profile")
def doctor_profile():

    if session.get("role") != "Doctor":
        return "Unauthorized", 403

    doctor = session["user"]

    return render_template(
        "doctor/profile.html",
        doctor=doctor
    )
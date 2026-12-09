from flask import Blueprint, render_template, request, redirect
from database import get_connection

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin/dashboard")
def admin_dashboard():

    conn = get_connection()

    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM doctors")
    doctor_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM patients")
    patient_count = cursor.fetchone()[0]



    cursor.execute("SELECT COUNT(*) FROM prescriptions")
    prescription_count = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return render_template(
        "admin/dashboard.html",
        doctor_count=doctor_count,
        patient_count=patient_count,
        prescription_count=prescription_count
    )
@admin_bp.route("/admin/doctors")
def doctors():

    conn = get_connection()

    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM doctors
        ORDER BY doctor_id
    """)

    doctors = cursor.fetchall()

    cursor.close()

    conn.close()

    return render_template(
        "doctors.html",
        doctors=doctors
    )
@admin_bp.route("/admin/doctors/add", methods=["GET", "POST"])
def add_doctor():

    if request.method == "POST":

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO doctors
            (
                doctor_name,
                specialization,
                phone,
                email,
                username,
                password
            )

            VALUES
            (%s,%s,%s,%s,%s,%s)
        """, (

            request.form["doctor_name"],
            request.form["specialization"],
            request.form["phone"],
            request.form["email"],
            request.form["username"],
            request.form["password"]

        ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect("/admin/doctors")

    return render_template("add_doctor.html")
@admin_bp.route("/admin/doctors/edit/<int:id>", methods=["GET", "POST"])
def edit_doctor(id):

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        cursor.execute("""
            UPDATE doctors
            SET
                doctor_name=%s,
                specialization=%s,
                phone=%s,
                email=%s,
                username=%s,
                password=%s
            WHERE doctor_id=%s
        """, (

            request.form["doctor_name"],
            request.form["specialization"],
            request.form["phone"],
            request.form["email"],
            request.form["username"],
            request.form["password"],
            id

        ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect("/admin/doctors")

    cursor.execute(
        "SELECT * FROM doctors WHERE doctor_id=%s",
        (id,)
    )

    doctor = cursor.fetchone()

    cursor.close()
    conn.close()

    return render_template(
        "edit_doctor.html",
        doctor=doctor
    )
@admin_bp.route("/admin/doctors/delete/<int:id>")
def delete_doctor(id):

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        "DELETE FROM doctors WHERE doctor_id=%s",
        (id,)
    )

    conn.commit()

    cursor.close()
    conn.close()

    return redirect("/admin/doctors")

@admin_bp.route("/admin/patients")
def patients():

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM patients
        ORDER BY patient_id
    """)

    patients = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "patients.html",
        patients=patients
    )
@admin_bp.route("/admin/patients/add", methods=["GET", "POST"])
def add_patient():

    if request.method == "POST":

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO patients
            (
                patient_name,
                age,
                gender,
                dob,
                phone,
                address,
                username,
                password
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (

            request.form["patient_name"],
            request.form["age"],
            request.form["gender"],
            request.form["dob"],
            request.form["phone"],
            request.form["address"],
            request.form["username"],
            request.form["password"]

        ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect("/admin/patients")

    return render_template("add_patient.html")
@admin_bp.route("/admin/patients/edit/<int:id>", methods=["GET","POST"])
def edit_patient(id):

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        cursor.execute("""
        UPDATE patients
        SET
            patient_name=%s,
            age=%s,
            gender=%s,
            dob=%s,
            phone=%s,
            address=%s,
            username=%s,
            password=%s
        WHERE patient_id=%s
        """,(

            request.form["patient_name"],
            request.form["age"],
            request.form["gender"],
            request.form["dob"],
            request.form["phone"],
            request.form["address"],
            request.form["username"],
            request.form["password"],
            id

        ))

        conn.commit()

        cursor.close()
        conn.close()

        return redirect("/admin/patients")

    cursor.execute(
        "SELECT * FROM patients WHERE patient_id=%s",
        (id,)
    )

    patient = cursor.fetchone()

    cursor.close()
    conn.close()

    return render_template(
        "edit_patient.html",
        patient=patient
    )
@admin_bp.route("/admin/patients/delete/<int:id>")
def delete_patient(id):

    conn = get_connection()
    cursor = conn.cursor()

    # Get all prescriptions of this patient
    cursor.execute("""
        SELECT prescription_id
        FROM prescriptions
        WHERE patient_id=%s
    """, (id,))

    prescriptions = cursor.fetchall()

    # Delete medicines and dispense history
    for prescription in prescriptions:

        prescription_id = prescription[0]

        cursor.execute("""
            SELECT medicine_id
            FROM prescription_medicines
            WHERE prescription_id=%s
        """, (prescription_id,))

        medicines = cursor.fetchall()

        for medicine in medicines:

            medicine_id = medicine[0]

            cursor.execute("""
                DELETE FROM medicine_dispense_history
                WHERE medicine_id=%s
            """, (medicine_id,))

        cursor.execute("""
            DELETE FROM prescription_medicines
            WHERE prescription_id=%s
        """, (prescription_id,))

    # Delete prescriptions
    cursor.execute("""
        DELETE FROM prescriptions
        WHERE patient_id=%s
    """, (id,))

    # Delete patient
    cursor.execute("""
        DELETE FROM patients
        WHERE patient_id=%s
    """, (id,))

    conn.commit()

    cursor.close()
    conn.close()

    return redirect("/admin/patients")
@admin_bp.route("/admin/prescriptions")
def prescriptions():

    conn = get_connection()

    cursor = conn.cursor(dictionary=True)

    cursor.execute("""

        SELECT

            p.prescription_id,

            d.doctor_name,

            pt.patient_name,

            p.diagnosis,

            p.prescription_date,

            p.status

        FROM prescriptions p

        INNER JOIN doctors d
            ON p.doctor_id = d.doctor_id

        INNER JOIN patients pt
            ON p.patient_id = pt.patient_id

        ORDER BY p.prescription_date DESC

    """)

    prescriptions = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "prescriptions.html",
        prescriptions=prescriptions
    )
@admin_bp.route("/admin/prescriptions/view/<int:id>")
def view_prescription(id):

    conn = get_connection()

    cursor = conn.cursor(dictionary=True)

    cursor.execute("""

        SELECT

            p.*,

            d.doctor_name,

            pt.patient_name

        FROM prescriptions p

        INNER JOIN doctors d
            ON p.doctor_id = d.doctor_id

        INNER JOIN patients pt
            ON p.patient_id = pt.patient_id

        WHERE prescription_id=%s

    """, (id,))

    prescription = cursor.fetchone()

    cursor.execute("""

        SELECT *

        FROM prescription_medicines

        WHERE prescription_id=%s

    """, (id,))

    medicines = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "view_prescription.html",
        prescription=prescription,
        medicines=medicines
    )
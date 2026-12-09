from flask import render_template, request, redirect, session, flash

from database import get_connection
from flask import Blueprint

auth_bp = Blueprint("auth", __name__)



@auth_bp.route("/", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        role = request.form["role"]
        username = request.form["username"]
        password = request.form["password"]

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        if role == "Admin":

            cursor.execute("""
                SELECT *
                FROM admin
                WHERE username=%s
                AND password=%s
            """, (username, password))

        elif role == "Doctor":

            cursor.execute("""
                SELECT *
                FROM doctors
                WHERE username=%s
                AND password=%s
            """, (username, password))

        elif role == "Medical Shop":

            cursor.execute("""
                SELECT *
                FROM medical_shops
                WHERE username=%s
                AND password=%s
            """, (username, password))

        elif role == "Patient":

            cursor.execute("""
                SELECT *
                FROM patients
                WHERE username=%s
                AND password=%s
            """, (username, password))

        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if user:

            session["logged_in"] = True
            session["role"] = role
            session["user"] = user

            if role == "Admin":
                return redirect("/admin/dashboard")

            elif role == "Doctor":
                return redirect("/doctor/dashboard")

            elif role == "Medical Shop":
                return redirect("/medicalshop/dashboard")

            elif role == "Patient":
                return redirect("/patient/dashboard")

        flash("Invalid Username or Password")

    return render_template("login.html")
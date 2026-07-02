import os
import io
import json
import base64
import datetime
import qrcode
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_file
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import firebase_admin
from firebase_admin import credentials, auth as admin_auth, firestore as admin_firestore
import pyrebase
from pyrebase.pyrebase import HTTPError
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Import your form classes from forms.py
from forms import RegistrationForm, PatientLoginForm, DoctorLoginForm, AdminLoginForm

# --- Flask App Initialization ---
app = Flask(__name__)
# Load secret key from environment — raises error if not set (no insecure fallback)
_secret_key = os.environ.get('SECRET_KEY')
if not _secret_key:
    raise RuntimeError(
        "[FATAL] SECRET_KEY is not set in environment variables. "
        "Add it to your .env file before starting the app."
    )
app.secret_key = _secret_key

# --- Firebase Admin SDK Initialization (For Backend Operations) ---
try:
    # Ensure 'firebase_key.json' is in the same directory
    cred = credentials.Certificate('firebase_key.json') 
    admin_app = firebase_admin.initialize_app(cred)
    admin_db = admin_firestore.client()
    print("[OK] Firebase Admin initialized successfully.")
except Exception as e:
    print(f"[ERROR] Error initializing Firebase Admin: {e}. Make sure 'firebase_key.json' is correct.")
    admin_db = None # Set db to None so app can still run to show error

# --- Pyrebase Initialization (For Client-side Auth Simulation) ---
try:
    # Ensure 'fbconfig.json' is in the same directory
    with open('fbconfig.json') as f:
        fb_config = json.load(f)
    
    # Store config in app.config to pass to templates
    app.config['FIREBASE_CONFIG'] = fb_config 
    
    firebase = pyrebase.initialize_app(fb_config)
    pb_auth = firebase.auth()
    print("[OK] Pyrebase (for client auth) initialized successfully.")
except Exception as e:
    print(f"[ERROR] Error initializing Pyrebase: {e}. Make sure 'fbconfig.json' is correct.")
    pb_auth = None # Set auth to None

# --- Decorators for Route Protection ---
# Valid staff roles that are allowed to access the system
STAFF_ROLES = {'doctor', 'nurse', 'receptionist', 'admin'}

def login_required(role="any"):
    """
    A decorator to ensure a user is logged in and has the correct role.
    Redirects to the appropriate login page if the check fails.
    
    role can be:
      - "any"          : any authenticated user
      - "patient"      : only patients
      - "doctor"       : only doctors
      - "admin"        : only admins
      - "nurse"        : only nurses
      - "receptionist" : only receptionists
      - "staff"        : any staff role (doctor, nurse, receptionist, admin)
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                flash('You must be logged in to view this page.', 'warning')
                return redirect(url_for('patient_login'))
            
            user_role = session.get('user_role')

            if role == "any":
                pass  # Any authenticated user is allowed
            elif role == "staff":
                if user_role not in STAFF_ROLES:
                    flash('Staff access only.', 'danger')
                    return redirect(url_for('patient_login'))
            elif user_role != role:
                flash(f'Access denied. You must be a {role} to view this page.', 'danger')
                if role == 'admin':
                    login_route = 'admin_login'
                elif role == 'doctor':
                    login_route = 'doctor_login'
                else:
                    login_route = 'patient_login'
                return redirect(url_for(login_route))
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# --- Error Handler ---
@app.errorhandler(404)
def page_not_found(e):
    if request.path.endswith(('.ico', '.png', '.jpg', '.css', '.js')):
        return "Not Found", 404
    flash("Page not found. We've redirected you to the homepage.", "warning")
    return redirect(url_for('home'))

# --- Public Routes ---
@app.route('/')
def home():
    # Renders home.html and passes 'home' to highlight the nav link
    return render_template('home.html', active_view='home')

@app.route('/about')
def about():
    return render_template('about.html', active_view='about')

@app.route('/services')
def services():
    return render_template('services.html', active_view='services')

@app.route('/schemes')
def schemes_page():
    return render_template('schemes.html', active_view='schemes')

@app.route('/support')
def support_page():
    return render_template('support.html', active_view='support')

@app.route('/privacy')
def privacy_page():
    return render_template('privacy.html', active_view='privacy')

@app.route('/terms')
def terms_page():
    return render_template('terms.html', active_view='terms')

@app.route('/emergency')
def emergency_page():
    return render_template('emergency.html', active_view='emergency')

@app.route('/api/emergency_fetch/<ehr_id>')
def emergency_fetch(ehr_id):
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500
        
    try:
        # Search by exact UID (which acts as EHR ID for now)
        doc_ref = admin_db.collection('patients').document(ehr_id)
        doc = doc_ref.get()
        
        if doc.exists:
            patient = doc.to_dict()
            # Return ONLY life-saving data, securely blocking PII like Aadhaar or address
            data = {
                'name': patient.get('name', 'Unknown'),
                'blood_type': patient.get('blood_type', 'O+ (Mock)'), # Mocking if empty
                'allergies': patient.get('allergies', 'Penicillin (Mock)'), # Mocking if empty
                'emergency_contact': patient.get('emergency_contact', '+91 9876543210 (Mock)'),
                'status': 'Found'
            }
            return jsonify({'success': True, 'data': data}), 200
        else:
            return jsonify({'success': False, 'message': 'No patient found with this ID'}), 404
            
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# --- Patient Authentication Routes ---
@app.route('/patient_register', methods=['GET', 'POST'])
def patient_register():
    if not admin_db or not pb_auth:
        flash('Firebase is not configured correctly. Registration is unavailable.', 'danger')
        return redirect(url_for('home'))
        
    form = RegistrationForm()
    if form.validate_on_submit():
        email = form.email.data
        password = form.password.data
        name = form.name.data
        aadhaar = form.aadhaar.data

        try:
            # Step 1: Create user in Firebase Authentication using Admin SDK
            user_record = admin_auth.create_user(email=email, password=password, display_name=name)
            
            # Step 2: Store additional patient data in Firestore
            patient_ref = admin_db.collection('patients').document(user_record.uid)
            patient_ref.set({
                'name': name,
                'aadhaar': aadhaar, # Note: Storing PII requires strong security rules
                'email': email,
                'phone_number': '', # Add other fields as needed
                'address': '',
                'status': 'Pending', # Patient requires 24-hour approval
                'created_at': admin_firestore.SERVER_TIMESTAMP
            })
            
            flash(f'Account created successfully! Your account will be activated within 24 hours after verification.', 'success')
            return redirect(url_for('patient_login'))

        except admin_auth.EmailAlreadyExistsError:
            form.email.errors.append('This email address is already registered. Please login.')
        except admin_auth.ConfigurationNotFoundError:
            flash('Setup Required: Please go to the Firebase Console -> Authentication -> Sign-in method, and enable "Email/Password".', 'danger')
        except HTTPError as e:
            flash('An error occurred during login after registration. Please log in manually.', 'warning')
            return redirect(url_for('patient_login'))
        except Exception as e:
            flash(f'An error occurred: {e}', 'danger')
    
    return render_template('patient_register.html', form=form, fb_config=app.config.get('FIREBASE_CONFIG', {}), active_view='patient_register')

@app.route('/patient_login', methods=['GET', 'POST'])
def patient_login():
    if not pb_auth:
        flash('Firebase is not configured. Login is unavailable.', 'danger')
        return redirect(url_for('home'))

    form = PatientLoginForm()
    if form.validate_on_submit():
        email = form.email.data
        password = form.password.data
        
        # Mock bypass for UI testing
        if email == 'user1@example.com' and password == 'password123':
            session['user_id'] = "mock_user1"
            session['user_role'] = 'patient'
            flash('Welcome back (Mock User)!', 'success')
            return redirect(url_for('patient_dashboard'))
            
        try:
            user = pb_auth.sign_in_with_email_and_password(email, password)
            
            # Verify this user is a patient (not a doctor trying to use this form)
            user_id = user['localId']
            doc_ref = admin_db.collection('patients').document(user_id)
            if not doc_ref.get().exists:
                 flash('This account is not registered as a patient.', 'danger')
                 return redirect(url_for('patient_login'))
                 
            patient_data = doc_ref.get().to_dict()
            if patient_data.get('status') == 'Pending':
                 flash('Your account is pending activation (within 24 hours). Please check back later.', 'warning')
                 return redirect(url_for('patient_login'))

            session['user_id'] = user_id
            session['id_token'] = user['idToken']
            session['user_role'] = 'patient'
            
            flash('Welcome back!', 'success')
            return redirect(url_for('patient_dashboard'))
        except HTTPError as e:
            error = json.loads(e.args[1])
            if error['error']['message'] == 'EMAIL_NOT_FOUND' or error['error']['message'] == 'INVALID_PASSWORD':
                flash('Invalid email or password. Please try again.', 'danger')
            else:
                flash('An error occurred during login. Please try again.', 'danger')
        except Exception as e:
             flash(f'An error occurred: {e}', 'danger')
    
    return render_template('patient_login.html', form=form, fb_config=app.config.get('FIREBASE_CONFIG', {}), active_view='patient_login')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been successfully logged out.', 'info')
    return redirect(url_for('home'))

@app.route('/set_language/<lang>')
def set_language(lang):
    if lang in ['en', 'ta']:
        session['lang'] = lang
    return redirect(request.referrer or url_for('home'))

# --- Patient Dashboard Routes ---
@app.route('/patient_dashboard')
@login_required(role="patient")
def patient_dashboard():
    try:
        user_id = session['user_id']
        
        # Mock bypass
        if user_id == "mock_user1":
            mock_data = {
                'name': 'Kavin Sivam',
                'aadhaar': 'XXXX-XXXX-1234',
                'email': 'user1@example.com',
                'phone_number': '+91 98XXXXXX01',
                'ehr_id': 'EHR-MOCK-1234'
            }
            return render_template('patient_dashboard.html', patient=mock_data, active_view='patient_dashboard')
            
        doc_ref = admin_db.collection('patients').document(user_id)
        doc = doc_ref.get()
        
        if doc.exists:
            patient_data = doc.to_dict()
            # Generate a pseudo-EHR ID from the Firebase UID if not explicitly stored
            patient_data['ehr_id'] = patient_data.get('ehr_id', f"EHR-{user_id[:6].upper()}")
            return render_template('patient_dashboard.html', patient=patient_data, active_view='patient_dashboard')
        else:
            flash('Could not find your patient data.', 'danger')
            return redirect(url_for('logout'))
    except Exception as e:
        flash(f'An error occurred: {e}', 'danger')
        return redirect(url_for('logout'))

@app.route('/patient_records')
@login_required(role="patient")
def patient_record_view():
    patient_id = session['user_id']
    prescriptions = []
    patient_data = {}

    # Handle mock user for UI testing
    if patient_id == "mock_user1":
        patient_data = {
            'name': 'Kavin Sivam',
            'aadhaar': 'XXXX-XXXX-1234',
            'email': 'user1@example.com',
            'phone_number': '+91 98XXXXXX01',
            'ehr_id': 'EHR-MOCK-1234'
        }
    else:
        try:
            patient_data = admin_db.collection('patients').document(patient_id).get().to_dict() or {}
            # Fetch real prescriptions for this patient
            prescriptions_ref = admin_db.collection('prescriptions').where('patient_uid', '==', patient_id).stream()
            for p in prescriptions_ref:
                p_data = p.to_dict()
                p_data['id'] = p.id
                prescriptions.append(p_data)
        except Exception as e:
            flash(f'Could not load records: {e}', 'warning')
        
    return render_template('patient_recordview.html', patient=patient_data, prescriptions=prescriptions, active_view='patient_records')

@app.route('/patient_health_card')
@login_required(role="patient")
def patient_health_card():
    patient_id = session['user_id']
    patient_data = {}

    if patient_id == "mock_user1":
        patient_data = {
            'name': 'Kavin Sivam',
            'aadhaar': 'XXXX-XXXX-1234',
            'email': 'user1@example.com',
            'phone_number': '+91 98XXXXXX01',
            'ehr_id': 'EHR-MOCK-1234',
            'blood_type': 'O+ Positive',
            'address': 'Chennai, Tamil Nadu'
        }
    else:
        try:
            if admin_db:
                doc = admin_db.collection('patients').document(patient_id).get()
                if doc.exists:
                    patient_data = doc.to_dict()
                    patient_data['ehr_id'] = patient_data.get('ehr_id', f"EHR-{patient_id[:6].upper()}")
        except Exception as e:
            flash(f'Error fetching patient data for PDF: {e}', 'danger')
            return redirect(url_for('patient_dashboard'))

    # Generate PDF in memory
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    
    # Draw PDF content
    c.setFont("Helvetica-Bold", 24)
    c.setFillColorRGB(0.06, 0.72, 0.50) # #10b981
    c.drawString(50, 750, "Tamil Nadu Health Network")
    
    c.setFont("Helvetica-Bold", 18)
    c.setFillColorRGB(0.1, 0.1, 0.1)
    c.drawString(50, 710, "Patient Health Card")
    
    c.setFont("Helvetica", 12)
    c.drawString(50, 670, f"Name: {patient_data.get('name', 'N/A')}")
    c.drawString(50, 650, f"EHR ID: {patient_data.get('ehr_id', 'N/A')}")
    c.drawString(50, 630, f"Email: {patient_data.get('email', 'N/A')}")
    c.drawString(50, 610, f"Phone: {patient_data.get('phone_number', 'N/A')}")
    c.drawString(50, 590, f"Blood Group: {patient_data.get('blood_type', 'N/A')}")
    c.drawString(50, 570, f"Address: {patient_data.get('address', 'N/A')}")
    
    c.setFont("Helvetica-Oblique", 10)
    c.setFillColorRGB(0.5, 0.5, 0.5)
    c.drawString(50, 530, f"Generated on: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    c.drawString(50, 515, "This is a computer-generated document.")
    
    c.save()
    buf.seek(0)
    
    return send_file(buf, as_attachment=True, download_name=f"Health_Card_{patient_data.get('ehr_id', 'EHR')}.pdf", mimetype='application/pdf')

@app.route('/patient_ai_insights', methods=['GET', 'POST'])
@login_required(role="patient")
def patient_ai_insights():
    patient_id = session['user_id']
    patient_data = {}

    # Mock bypass for UI testing
    if patient_id == "mock_user1":
        patient_data = {
            'name': 'Kavin Sivam',
            'email': 'user1@example.com',
            'ehr_id': 'EHR-MOCK-1234'
        }
    else:
        try:
            if admin_db:
                doc = admin_db.collection('patients').document(patient_id).get()
                if doc.exists:
                    patient_data = doc.to_dict()
                else:
                    flash('Patient record not found.', 'warning')
        except Exception as e:
            flash(f'Could not load AI insights data: {e}', 'warning')

    # Logic is handled heavily on frontend with JS for dynamic chart updates
    return render_template('patient_ai_insights.html', patient=patient_data, active_view='patient_ai_insights')


@app.route('/patient_book_appointment', methods=['GET', 'POST'])
@login_required(role="patient")
def patient_appointment_book():
    patient_id = session['user_id']

    # Provide mock patient data for demo user
    if patient_id == "mock_user1":
        patient_data = {
            'name': 'Kavin Sivam',
            'email': 'user1@example.com',
            'ehr_id': 'EHR-MOCK-1234'
        }
    else:
        try:
            patient_data = admin_db.collection('patients').document(patient_id).get().to_dict() or {}
            patient_data.setdefault('ehr_id', f"EHR-{patient_id[:6].upper()}")
        except Exception:
            patient_data = {}

    if request.method == 'POST':
        department = request.form.get('department', '').strip()
        appt_date  = request.form.get('appointment-date', '').strip()
        appt_time  = request.form.get('appointment-time', '').strip()
        reason     = request.form.get('reason', '').strip()

        if not department or not appt_date or not appt_time or not reason:
            flash('Please fill in all required fields.', 'danger')
            return render_template('patient_appointmentbook.html', patient=patient_data, active_view='patient_appointment')

        # Save to Firestore (skip for mock user)
        if admin_db and patient_id != "mock_user1":
            try:
                admin_db.collection('appointments').add({
                    'patient_uid':    patient_id,
                    'patient_name':   patient_data.get('name', 'Unknown'),
                    'patient_email':  patient_data.get('email', ''),
                    'department':     department,
                    'date':           appt_date,
                    'time':           appt_time,
                    'reason':         reason,
                    'status':         'Pending',
                    'created_at':     admin_firestore.SERVER_TIMESTAMP
                })
            except Exception as e:
                flash(f'Could not save appointment: {e}', 'danger')
                return render_template('patient_appointmentbook.html', patient=patient_data, active_view='patient_appointment')

        flash(f'Appointment requested for {department} on {appt_date} at {appt_time}. You will be notified once confirmed.', 'success')
        return redirect(url_for('patient_dashboard'))

    return render_template('patient_appointmentbook.html', patient=patient_data, active_view='patient_appointment')

@app.route('/patient_manage_profile', methods=['GET', 'POST'])
@login_required(role="patient")
def patient_manage_profile():
    user_id = session['user_id']
    doc_ref = admin_db.collection('patients').document(user_id)
    
    if request.method == 'POST':
        # Update logic
        phone = request.form.get('phone_number')
        address = request.form.get('address')
        try:
            doc_ref.update({
                'phone_number': phone,
                'address': address
            })
            flash('Profile updated successfully!', 'success')
        except Exception as e:
            flash(f'Error updating profile: {e}', 'danger')
        return redirect(url_for('patient_manage_profile'))
        
    patient_data = doc_ref.get().to_dict()
    return render_template('patient_manage_profile.html', patient=patient_data, active_view='patient_profile')

# --- Doctor Authentication Routes ---
@app.route('/doctor_login', methods=['GET', 'POST'])
def doctor_login():
    if not pb_auth:
        flash('Firebase is not configured. Login is unavailable.', 'danger')
        return redirect(url_for('home'))

    form = DoctorLoginForm()
    if form.validate_on_submit():
        email = form.email.data
        password = form.password.data

        # ── Mock bypass for UI testing ──────────────────────────────
        if email == 'doctor@example.com' and password == 'doctor123':
            session['user_id'] = "mock_doctor1"
            session['user_role'] = 'doctor'
            session['doctor_name'] = 'Dr. Ramesh Kumar'
            flash('Welcome back, Dr. Ramesh Kumar! (Mock Login)', 'success')
            return redirect(url_for('doctor_dashboard'))
        # ────────────────────────────────────────────────────────────

        try:
            user = pb_auth.sign_in_with_email_and_password(email, password)
            user_id = user['localId']
            
            # Authorization Check: Verify this user is in the 'doctors' collection
            doc_ref = admin_db.collection('doctors').document(user_id)
            doc = doc_ref.get()
            
            if doc.exists:
                session['user_id'] = user_id
                session['user_role'] = 'doctor'
                session['id_token'] = user['idToken']
                session['doctor_name'] = doc.to_dict().get('name', 'Doctor') # Store name in session
                
                flash(f'Welcome back, {session["doctor_name"]}!', 'success')
                return redirect(url_for('doctor_dashboard'))
            else:
                flash('This account does not have doctor privileges.', 'danger')
        except HTTPError as e:
            flash('Invalid email or password. Please try again.', 'danger')
        except Exception as e:
            flash(f'An error occurred: {e}', 'danger')
            
    return render_template('doctor_login.html', form=form, fb_config=app.config.get('FIREBASE_CONFIG', {}), active_view='doctor_login')


# --- Doctor Dashboard Routes ---
@app.route('/doctor_dashboard')
@login_required(role="doctor")
def doctor_dashboard():
    # Get doctor's name from session
    doctor_name = session.get('doctor_name', 'Doctor')
    # Add logic here to fetch appointments, stats, etc.
    return render_template('doctor_dashboard.html', doctor_name=doctor_name, active_view='doctor_dashboard')

@app.route('/doctor_prescribe', methods=['GET', 'POST'])
@login_required(role="doctor")
def doctor_prescribe():
    doctor_name = session.get('doctor_name', 'Doctor')
    
    if request.method == 'POST':
        # Accept prescription from the form and save to Firestore
        patient_uid = request.form.get('patient_uid')
        diagnosis = request.form.get('diagnosis')
        medications = request.form.get('medications')
        notes = request.form.get('notes')
        
        if not patient_uid or not medications:
            flash('Patient ID and Medications are required.', 'danger')
            return redirect(url_for('doctor_prescribe'))
            
        try:
            # Check if patient exists (skip for mock doctor)
            rx_id = None
            if admin_db and session.get('user_id') != 'mock_doctor1':
                doc_ref = admin_db.collection('patients').document(patient_uid)
                if not doc_ref.get().exists:
                    flash('Patient not found with that ID.', 'danger')
                    return redirect(url_for('doctor_prescribe'))

            # Build prescription payload
            rx_data = {
                'patient_uid': patient_uid,
                'doctor_name': doctor_name,
                'doctor_uid':  session.get('user_id'),
                'diagnosis':   diagnosis,
                'medications': medications,
                'notes':       notes,
                'date':        datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            }

            # Save to Firestore (skip for mock)
            if admin_db and session.get('user_id') != 'mock_doctor1':
                _, rx_ref = admin_db.collection('prescriptions').add(rx_data)
                rx_id = rx_ref.id

                # Create a notification for the patient
                admin_db.collection('notifications').add({
                    'patient_uid': patient_uid,
                    'type': 'prescription',
                    'title': 'New Prescription Issued',
                    'message': f'Dr. {doctor_name} has issued a new prescription for {diagnosis}.',
                    'timestamp': admin_firestore.SERVER_TIMESTAMP,
                    'read': False
                })
            else:
                rx_id = 'MOCK-RX-001'

            # --- Generate QR Code ---
            qr_payload = (
                f"EHR-PRESCRIPTION\n"
                f"ID: {rx_id}\n"
                f"Patient UID: {patient_uid}\n"
                f"Doctor: {doctor_name}\n"
                f"Diagnosis: {diagnosis}\n"
                f"Date: {rx_data['date']}\n"
                f"Verify at: http://127.0.0.1:5000/patient_records"
            )
            qr_img = qrcode.make(qr_payload)
            buf = io.BytesIO()
            qr_img.save(buf, format='PNG')
            qr_b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
            qr_data_url = f"data:image/png;base64,{qr_b64}"

            return render_template(
                'doctor_prescribe.html',
                doctor_name=doctor_name,
                active_view='doctor_prescribe',
                qr_data_url=qr_data_url,
                rx_id=rx_id,
                rx_patient=patient_uid,
                rx_diagnosis=diagnosis
            )

        except Exception as e:
            flash(f'Error saving prescription: {e}', 'danger')

    return render_template('doctor_prescribe.html', doctor_name=doctor_name, active_view='doctor_prescribe')

@app.route('/doctor_view_patient', methods=['GET', 'POST'])
@login_required(role="doctor")
def doctor_view_patient():
    patient_id = request.args.get('id')  # Get patient ID from URL (e.g., ?id=...)
    if not patient_id:
        flash('No patient ID provided.', 'danger')
        return redirect(url_for('doctor_dashboard'))

    # Fetch patient data — wrapped in try/except for Firebase resilience
    try:
        doc = admin_db.collection('patients').document(patient_id).get()
        patient_data = doc.to_dict() if doc.exists else None
    except Exception as e:
        flash(f'Could not connect to database: {e}', 'danger')
        return redirect(url_for('doctor_dashboard'))

    if not patient_data:
        flash('Patient not found.', 'danger')
        return redirect(url_for('doctor_dashboard'))

    if request.method == 'POST':
        note_subject = request.form.get('note-subject', '').strip()
        note_details = request.form.get('note-details', '').strip()
        doctor_name  = session.get('doctor_name', 'Doctor')

        if not note_subject or not note_details:
            flash('Note subject and details are required.', 'danger')
        else:
            try:
                admin_db.collection('patients').document(patient_id).collection('notes').add({
                    'subject':     note_subject,
                    'details':     note_details,
                    'doctor_name': doctor_name,
                    'doctor_uid':  session.get('user_id'),
                    'timestamp':   admin_firestore.SERVER_TIMESTAMP
                })
                flash('Clinical note saved successfully.', 'success')
            except Exception as e:
                flash(f'Error saving note: {e}', 'danger')
        return redirect(url_for('doctor_view_patient', id=patient_id))

    # Fetch real records from Firestore subcollections
    patient_records = {'notes': [], 'prescriptions': [], 'labs': []}
    try:
        # Clinical notes
        notes_ref = admin_db.collection('patients').document(patient_id).collection('notes')\
            .order_by('timestamp', direction=admin_firestore.Query.DESCENDING).stream()
        for n in notes_ref:
            nd = n.to_dict()
            nd['id'] = n.id
            # Convert Firestore timestamp to readable string
            if nd.get('timestamp'):
                nd['timestamp_str'] = nd['timestamp'].strftime('%d %b %Y, %I:%M %p')
            patient_records['notes'].append(nd)

        # Prescriptions
        rx_ref = admin_db.collection('prescriptions').where('patient_uid', '==', patient_id).stream()
        for p in rx_ref:
            pd = p.to_dict()
            pd['id'] = p.id
            patient_records['prescriptions'].append(pd)

        # Lab reports
        labs_ref = admin_db.collection('patients').document(patient_id).collection('lab_reports').stream()
        for l in labs_ref:
            ld = l.to_dict()
            ld['id'] = l.id
            patient_records['labs'].append(ld)

    except Exception as e:
        flash(f'Could not load some records: {e}', 'warning')

    return render_template('doctor_view_patient.html', patient=patient_data, records=patient_records, active_view='doctor_view_patient')

# --- Admin Routes ---
@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if 'user_id' in session and session.get('user_role') == 'admin':
        return redirect(url_for('admin_dashboard'))

    form = AdminLoginForm()
    if form.validate_on_submit():
        entered_user = form.email.data
        entered_pass = form.password.data
        
        # Load admin credentials from environment variables (not hardcoded)
        admin_username = os.environ.get('ADMIN_USERNAME', 'admin')
        admin_password = os.environ.get('ADMIN_PASSWORD', '')
        
        if entered_user == admin_username and entered_pass == admin_password:
            session['user_id'] = "mock_admin"
            session['user_role'] = 'admin'
            flash('Welcome, System Administrator.', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid admin credentials.', 'danger')

    return render_template('admin_login.html', form=form, active_view='admin_login')

@app.route('/admin_dashboard')
@login_required(role="admin")
def admin_dashboard():
    # Mock global statistics for the Admin Dashboard
    stats = {
        'total_patients': 12543,
        'total_doctors': 850,
        'total_hospitals': 45,
        'total_records': 350000
    }
    
    # Mock unapproved doctors
    pending_doctors = [
        {'id': 'D001', 'name': 'Dr. Suresh Kumar', 'specialty': 'Cardiology', 'hospital': 'Chennai GH'},
        {'id': 'D002', 'name': 'Dr. Priya Ramesh', 'specialty': 'Pediatrics', 'hospital': 'Madurai GH'}
    ]
    
    return render_template('admin_dashboard.html', stats=stats, pending_doctors=pending_doctors, active_view='admin_dashboard')

@app.route('/admin_manage_users')
@login_required(role="admin")
def admin_manage_users():
    patients = []
    doctors = []
    
    try:
        if admin_db:
            # Fetch real patients from Firestore
            p_docs = admin_db.collection('patients').stream()
            for doc in p_docs:
                p_data = doc.to_dict()
                p_data['uid'] = doc.id
                patients.append(p_data)
                
            # Fetch real doctors from Firestore
            d_docs = admin_db.collection('doctors').stream()
            for doc in d_docs:
                d_data = doc.to_dict()
                d_data['uid'] = doc.id
                doctors.append(d_data)
    except Exception as e:
        flash(f"Error connecting to database: {e}", "danger")
        
    return render_template('admin_manage_users.html', patients=patients, doctors=doctors, active_view='admin_dashboard')

@app.route('/admin/user_action', methods=['POST'])
@login_required(role="admin")
def admin_user_action():
    uid = request.form.get('uid')
    role = request.form.get('role')
    action = request.form.get('action')
    
    if not uid or not role or not action:
        flash("Invalid request parameters.", "danger")
        return redirect(url_for('admin_manage_users'))
        
    if not admin_db or not pb_auth:
        flash("Firebase backend not connected. Cannot perform action.", "danger")
        return redirect(url_for('admin_manage_users'))
        
    try:
        collection_name = 'patients' if role == 'patient' else 'doctors'
        
        if action == 'delete':
            # Delete from Firestore DB
            admin_db.collection(collection_name).document(uid).delete()
            # Try to delete from Firebase Auth (will fail silently if UID doesn't perfectly match Auth due to mocks, but works in production)
            try:
                admin_auth.delete_user(uid)
            except Exception as e:
                print(f"Auth deletion skipped/failed: {e}")
            flash(f"{role.capitalize()} account deleted successfully.", "success")
            
        elif action == 'approve':
            admin_db.collection(collection_name).document(uid).update({'status': 'Approved'})
            flash(f"{role.capitalize()} verified and approved successfully.", "success")
            
        else:
            flash("Unknown action.", "warning")
            
    except Exception as e:
        flash(f"Error performing action: {e}", "danger")
        
    return redirect(url_for('admin_manage_users'))

# ============================================================
# NEW FEATURE ROUTES (Phase 1-4 Additions)
# ============================================================

# --- Patient: Lab Reports Hub ---
@app.route('/patient_lab_reports')
@login_required(role="patient")
def patient_lab_reports():
    patient_id = session['user_id']
    patient_data = {}
    try:
        if admin_db and patient_id != "mock_user1":
            doc = admin_db.collection('patients').document(patient_id).get()
            if doc.exists:
                patient_data = doc.to_dict()
    except Exception:
        pass
    return render_template('patient_lab_reports.html', patient=patient_data, active_view='patient_lab_reports')

@app.route('/api/add_lab_report', methods=['POST'])
@login_required(role="patient")
def add_lab_report():
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500
    
    patient_id = session['user_id']
    if patient_id == "mock_user1":
        return jsonify({'success': True, 'message': 'Mock save successful'}), 200
        
    try:
        data = request.json
        if not data:
            return jsonify({'success': False, 'message': 'No data provided'}), 400
            
        report = {
            'lab_name': data.get('lab_name', 'Unknown Lab'),
            'test_date': data.get('test_date', ''),
            'category': data.get('category', 'blood'),
            'test_name': data.get('test_name', 'Custom Test'),
            'status': data.get('status', 'Normal'),
            'metrics': {
                'hba1c': data.get('hba1c'),
                'cholesterol': data.get('cholesterol'),
                'hemoglobin': data.get('hemoglobin')
            },
            'created_at': admin_firestore.SERVER_TIMESTAMP
        }
        
        admin_db.collection('patients').document(patient_id).collection('lab_reports').add(report)
        return jsonify({'success': True, 'message': 'Lab report saved successfully'}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/get_lab_reports', methods=['GET'])
@login_required(role="patient")
def get_lab_reports():
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500
        
    patient_id = session['user_id']
    if patient_id == "mock_user1":
        return jsonify({'success': True, 'reports': []}), 200
        
    try:
        reports_ref = admin_db.collection('patients').document(patient_id).collection('lab_reports').stream()
        reports = []
        for r in reports_ref:
            r_data = r.to_dict()
            r_data['id'] = r.id
            reports.append(r_data)
        
        # Sort client-friendly by date python side
        reports.sort(key=lambda x: x.get('test_date', ''))
        return jsonify({'success': True, 'reports': reports}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


# --- Patient: Family Accounts ---
@app.route('/patient_family')
@login_required(role="patient")
def patient_family():
    patient_id = session['user_id']
    patient_data = {'name': 'Kavin Sivam'}
    try:
        if admin_db and patient_id != "mock_user1":
            doc = admin_db.collection('patients').document(patient_id).get()
            if doc.exists:
                patient_data = doc.to_dict()
    except Exception:
        pass
    return render_template('patient_family.html', patient=patient_data, active_view='patient_family')

# --- Doctor / Patient: Video Consultation (Jitsi) ---
@app.route('/video_consult')
@login_required(role="any")
def doctor_video_consult():
    return render_template('doctor_video_consult.html', active_view='video_consult')

# --- Admin: Billing & Invoices ---
@app.route('/admin_billing')
@login_required(role="admin")
def admin_billing():
    return render_template('admin_billing.html', active_view='admin_billing')

# --- Admin: Pharmacy Inventory ---
@app.route('/admin_pharmacy')
@login_required(role="admin")
def admin_pharmacy():
    return render_template('admin_pharmacy.html', active_view='admin_pharmacy')

# --- ABHA Integration (Patient) ---
@app.route('/abha_integration')
@login_required(role="patient")
def abha_integration():
    patient_id = session['user_id']
    patient_data = {'name': 'Kavin Sivam'}
    try:
        if admin_db and patient_id != "mock_user1":
            doc = admin_db.collection('patients').document(patient_id).get()
            if doc.exists:
                patient_data = doc.to_dict()
    except Exception:
        pass
    return render_template('abha_integration.html', patient=patient_data, active_view='abha_integration')

# --- Nurse Dashboard ---
@app.route('/nurse_dashboard')
@login_required(role="staff")
def nurse_dashboard():
    return render_template('nurse_dashboard.html', active_view='nurse_dashboard')

# --- Receptionist Dashboard ---
@app.route('/receptionist_dashboard')
@login_required(role="staff")
def receptionist_dashboard():
    return render_template('receptionist_dashboard.html', active_view='receptionist_dashboard')


# ============================================================
# STAFF API ROUTES — Nurse & Receptionist Data Endpoints
# ============================================================

@app.route('/api/save_vitals', methods=['POST'])
@login_required(role="staff")
def api_save_vitals():
    """Save patient vitals recorded by nursing staff to Firestore."""
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500

    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'No data provided'}), 400

    patient_id = data.get('patient_id', '').strip()
    if not patient_id:
        return jsonify({'success': False, 'message': 'Patient ID is required'}), 400

    try:
        vitals = {
            'systolic_bp':  data.get('systolic_bp'),
            'diastolic_bp': data.get('diastolic_bp'),
            'heart_rate':   data.get('heart_rate'),
            'spo2':         data.get('spo2'),
            'temperature':  data.get('temperature'),
            'weight':       data.get('weight'),
            'patient_name': data.get('patient_name', 'Unknown'),
            'recorded_by':  session.get('user_id', 'staff'),
            'recorded_at':  admin_firestore.SERVER_TIMESTAMP
        }
        admin_db.collection('patients').document(patient_id).collection('vitals').add(vitals)
        return jsonify({'success': True, 'message': 'Vitals saved successfully'}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


@app.route('/api/register_walkin', methods=['POST'])
@login_required(role="staff")
def api_register_walkin():
    """Register a walk-in patient at the receptionist desk."""
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500

    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'No data provided'}), 400

    try:
        walkin = {
            'name':       data.get('name', '').strip(),
            'age':        data.get('age'),
            'gender':     data.get('gender', ''),
            'phone':      data.get('phone', ''),
            'complaint':  data.get('complaint', ''),
            'doctor':     data.get('doctor', ''),
            'token':      data.get('token', ''),
            'registered_by': session.get('user_id', 'receptionist'),
            'registered_at': admin_firestore.SERVER_TIMESTAMP,
            'status':     'Waiting'
        }
        if not walkin['name']:
            return jsonify({'success': False, 'message': 'Patient name is required'}), 400

        admin_db.collection('walkins').add(walkin)
        return jsonify({'success': True, 'message': 'Walk-in registered successfully'}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/rate_doctor', methods=['POST'])
@login_required(role="patient")
def api_rate_doctor():
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500
    
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'No data provided'}), 400
    
    try:
        rating_doc = {
            'prescription_id': data.get('prescription_id'),
            'doctor_uid': data.get('doctor_uid'),
            'patient_uid': session.get('user_id'),
            'rating': data.get('rating'),
            'review': data.get('review', ''),
            'timestamp': admin_firestore.SERVER_TIMESTAMP
        }
        admin_db.collection('doctor_ratings').add(rating_doc)
        return jsonify({'success': True, 'message': 'Rating submitted successfully'}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/notifications', methods=['GET'])
@login_required(role="patient")
def api_notifications():
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500
    
    patient_id = session.get('user_id')
    if patient_id == "mock_user1":
        return jsonify({'success': True, 'notifications': []}), 200

    try:
        notifs_ref = admin_db.collection('notifications').where('patient_uid', '==', patient_id).order_by('timestamp', direction=admin_firestore.Query.DESCENDING).limit(10).stream()
        notifications = []
        for n in notifs_ref:
            ndata = n.to_dict()
            ndata['id'] = n.id
            # Convert timestamp to string if present
            if 'timestamp' in ndata and ndata['timestamp']:
                ndata['time_str'] = ndata['timestamp'].strftime('%b %d, %I:%M %p')
            else:
                ndata['time_str'] = 'Just now'
            notifications.append(ndata)
            
        return jsonify({'success': True, 'notifications': notifications}), 200
    except Exception as e:
        # Ignore index errors if composite index is not yet built, just return empty or unordered
        try:
             notifs_ref = admin_db.collection('notifications').where('patient_uid', '==', patient_id).limit(10).stream()
             notifications = []
             for n in notifs_ref:
                 ndata = n.to_dict()
                 ndata['id'] = n.id
                 ndata['time_str'] = 'Recent'
                 notifications.append(ndata)
             return jsonify({'success': True, 'notifications': notifications}), 200
        except Exception:
             return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/notifications/clear', methods=['POST'])
@login_required(role="patient")
def api_notifications_clear():
    if not admin_db:
        return jsonify({'success': False, 'message': 'Database not connected'}), 500
    patient_id = session.get('user_id')
    try:
        notifs_ref = admin_db.collection('notifications').where('patient_uid', '==', patient_id).where('read', '==', False).stream()
        for doc in notifs_ref:
            doc.reference.update({'read': True})
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# --- Main Execution ---
if __name__ == '__main__':
    # Read debug mode from .env — set FLASK_DEBUG=False in production
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() in ('true', '1', 'yes')
    app.run(debug=debug_mode)
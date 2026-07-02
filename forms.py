from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Regexp

class RegistrationForm(FlaskForm):
    """Patient registration form."""
    name = StringField(
        label='Full Name', 
        validators=[DataRequired(), Length(min=3, max=100)]
    )
    aadhaar = StringField(
        label='Aadhaar Number',
        validators=[
            DataRequired(), 
            Regexp(r'^\d{12}$', message='Aadhaar number must be 12 digits.')
        ]
    )
    email = StringField(
        label='Email ID', 
        validators=[DataRequired(), Email()]
    )
    password = PasswordField(
        label='Create Password', 
        validators=[DataRequired(), Length(min=8, message='Password must be at least 8 characters.')]
    )
    confirm_password = PasswordField(
        label='Confirm Password', 
        validators=[
            DataRequired(), 
            EqualTo('password', message='Passwords must match.')
        ]
    )
    submit = SubmitField('Register Account')

class PatientLoginForm(FlaskForm):
    """Patient login form."""
    email = StringField(
        label='Email or Aadhaar Number', 
        validators=[DataRequired()]
    )
    password = PasswordField(
        label='Password', 
        validators=[DataRequired()]
    )
    submit = SubmitField('Login')

class DoctorLoginForm(FlaskForm):
    """Doctor login form (using email as per your app.py)."""
    email = StringField(
        label='Registered Email', 
        validators=[DataRequired(), Email()]
    )
    password = PasswordField(
        label='Password', 
        validators=[DataRequired()]
    )
    submit = SubmitField('Login to Portal')

class AdminLoginForm(FlaskForm):
    """Admin login form."""
    email = StringField(
        label='Admin User ID', 
        validators=[DataRequired()]
    )
    password = PasswordField(
        label='Password', 
        validators=[DataRequired()]
    )
    submit = SubmitField('Access Dashboard')

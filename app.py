import os
import uuid
import boto3
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from botocore.exceptions import NoCredentialsError

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'supersecretkey')

# Database Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'mysql+pymysql://root:root@db:3306/todo_db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# AWS S3 Configuration
S3_BUCKET = os.getenv('S3_BUCKET')
S3_REGION = os.getenv('S3_REGION')
AWS_ACCESS_KEY = os.getenv('AWS_ACCESS_KEY_ID')
AWS_SECRET_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')

s3_client = boto3.client(
    's3',
    aws_access_key_id=AWS_ACCESS_KEY,
    aws_secret_access_key=AWS_SECRET_KEY,
    region_name=S3_REGION
) if AWS_ACCESS_KEY and AWS_SECRET_KEY else None

# Models
class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    status = db.Column(db.Boolean, default=False)
    attachment_url = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

def upload_file_to_s3(file, secure_name):
    if not s3_client or not S3_BUCKET:
        print("S3 credentials not fully configured. Simulating upload locally.")
        # Fallback to local upload for testing if S3 is not configured
        if not os.path.exists('static/uploads'):
            os.makedirs('static/uploads')
        file_path = os.path.join('static/uploads', secure_name)
        file.save(file_path)
        return url_for('static', filename=f'uploads/{secure_name}')
    
    try:
        s3_client.upload_fileobj(
            file,
            S3_BUCKET,
            secure_name,
            ExtraArgs={"ACL": "public-read", "ContentType": file.content_type}
        )
        return f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/{secure_name}"
    except NoCredentialsError:
        print("AWS Credentials not available")
        return None
    except Exception as e:
        print(f"Error uploading to S3: {e}")
        return None

@app.route('/')
def index():
    tasks = Task.query.order_by(Task.created_at.desc()).all()
    return render_template('index.html', tasks=tasks)

@app.route('/add', methods=['POST'])
def add_task():
    title = request.form.get('title')
    file = request.files.get('attachment')
    
    if not title:
        flash("Task title is required!", "error")
        return redirect(url_for('index'))

    attachment_url = None
    if file and file.filename != '':
        secure_name = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
        attachment_url = upload_file_to_s3(file, secure_name)

    new_task = Task(title=title, attachment_url=attachment_url)
    db.session.add(new_task)
    db.session.commit()
    flash("Task added successfully!", "success")
    
    return redirect(url_for('index'))

@app.route('/complete/<int:task_id>')
def complete_task(task_id):
    task = Task.query.get_or_404(task_id)
    task.status = not task.status
    db.session.commit()
    return redirect(url_for('index'))

@app.route('/delete/<int:task_id>')
def delete_task(task_id):
    task = Task.query.get_or_404(task_id)
    db.session.delete(task)
    db.session.commit()
    return redirect(url_for('index'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000, debug=True)

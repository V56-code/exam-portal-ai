from datetime import datetime, timedelta
from app import app
from extensions import db
from models import User, Exam, Question

def seed_db():
    with app.app_context():
        db.drop_all()
        db.create_all()

        teacher = User(name="Dr. A. Sharma", email="teacher@quantum.edu", role="teacher")
        teacher.set_password("teacher123")
        
        student = User(name="Rahul Verma", email="student@quantum.edu", role="student")
        student.set_password("student123")

        db.session.add_all([teacher, student])
        db.session.flush()

        exam = Exam(
            title="Mid-Semester Examination — Basics of Computer & C",
            subject_code="CSE101",
            duration_minutes=60,
            start_at=datetime.utcnow() - timedelta(hours=1),
            end_at=datetime.utcnow() + timedelta(days=7),
            is_published=True,
            created_by=teacher.id,
        )
        db.session.add(exam)
        db.session.flush()

        questions = [
            Question(exam_id=exam.id, order_no=1, type="mcq", max_marks=2, text="Format specifier for integer in C?", option_a="%f", option_b="%d", option_c="%c", option_d="%s", correct_option="B"),
            Question(exam_id=exam.id, order_no=2, type="descriptive", max_marks=5, text="Write a C program to find the largest element in an array.", rubric="2 marks structure, 2 marks logic, 1 mark explanation.")
        ]
        db.session.add_all(questions)
        exam.recalculate_total_marks()

        db.session.commit()
        print("Database seeded successfully!")

if __name__ == "__main__":
    seed_db()
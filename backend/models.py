from datetime import datetime, timedelta
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db, login_manager

class User(UserMixin, db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'teacher' | 'student'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    submissions = db.relationship("Submission", backref="student", lazy=True, foreign_keys="Submission.student_id")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

class Exam(db.Model):
    __tablename__ = "exam"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    subject_code = db.Column(db.String(40), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    total_marks = db.Column(db.Integer, nullable=False, default=0)
    start_at = db.Column(db.DateTime, nullable=True)
    end_at = db.Column(db.DateTime, nullable=True)
    is_published = db.Column(db.Boolean, default=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    
    questions = db.relationship("Question", backref="exam", lazy=True, cascade="all, delete-orphan", order_by="Question.order_no")
    submissions = db.relationship("Submission", backref="exam", lazy=True, cascade="all, delete-orphan") # FIX: Added submissions relationship
    
    def recalculate_total_marks(self):
        total = db.session.query(db.func.sum(Question.max_marks)).filter(Question.exam_id == self.id).scalar()
        self.total_marks = total or 0

class Question(db.Model):
    __tablename__ = "question"
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False)
    order_no = db.Column(db.Integer, nullable=False, default=1)
    type = db.Column(db.String(20), nullable=False, default="descriptive")
    text = db.Column(db.Text, nullable=False)
    max_marks = db.Column(db.Integer, nullable=False, default=5)
    
    option_a = db.Column(db.String(500))
    option_b = db.Column(db.String(500))
    option_c = db.Column(db.String(500))
    option_d = db.Column(db.String(500))
    correct_option = db.Column(db.String(1))
    
    model_answer = db.Column(db.Text)
    rubric = db.Column(db.Text)
    co_tag = db.Column(db.String(20))
    bloom_level = db.Column(db.String(20))

    answers = db.relationship("Answer", backref="question", lazy=True) # FIX: Added answers relationship

class Submission(db.Model):
    __tablename__ = "submission"
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ends_at = db.Column(db.DateTime, nullable=False)
    submitted_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="in_progress")
    total_score = db.Column(db.Float, default=0.0)
    ai_total_score = db.Column(db.Float, default=0.0)
    teacher_total_score = db.Column(db.Float, nullable=True)

    answers = db.relationship("Answer", backref="submission", lazy=True, cascade="all, delete-orphan") # FIX: Added answers relationship

    __table_args__ = (db.UniqueConstraint("exam_id", "student_id", name="uq_submission_exam_student"),)

    @staticmethod
    def create_for(exam: "Exam", student_id: int) -> "Submission":
        started = datetime.utcnow()
        return Submission(exam_id=exam.id, student_id=student_id, started_at=started, ends_at=started + timedelta(minutes=exam.duration_minutes))

    def seconds_remaining(self) -> int:
        delta = (self.ends_at - datetime.utcnow()).total_seconds()
        return max(0, int(delta))

class Answer(db.Model):
    __tablename__ = "answer"
    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(db.Integer, db.ForeignKey("submission.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    answer_text = db.Column(db.Text)
    selected_option = db.Column(db.String(1))
    
    ai_score = db.Column(db.Float, nullable=True)
    ai_feedback = db.Column(db.Text)
    teacher_score = db.Column(db.Float, nullable=True)
    teacher_feedback = db.Column(db.Text)
    final_score = db.Column(db.Float, default=0.0)
    saved_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("submission_id", "question_id", name="uq_answer_sub_q"),)

class AIGradingLog(db.Model):
    __tablename__ = "ai_grading_log"
    id = db.Column(db.Integer, primary_key=True)
    answer_id = db.Column(db.Integer, db.ForeignKey("answer.id"), nullable=False)
    model_name = db.Column(db.String(120), nullable=False)
    raw_response = db.Column(db.Text)
    latency_ms = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
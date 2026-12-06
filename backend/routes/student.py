from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from sqlalchemy import or_
from datetime import datetime
from extensions import db
from models import Exam, Submission, Answer, Question

student_bp = Blueprint('student', __name__, url_prefix='/student')

@student_bp.before_request
@login_required
def require_student():
    if current_user.role != 'student':
        flash('Access denied. Students only.', 'danger')
        return redirect(url_for('auth.login'))

@student_bp.route('/dashboard')
def dashboard():
    now = datetime.now() # Changed from utcnow()
    
    # Fixed the SQLAlchemy null-check logic using or_ and is_(None)
    available_exams = Exam.query.filter(
        Exam.is_published == True,
        or_(Exam.start_at.is_(None), Exam.start_at <= now),
        or_(Exam.end_at.is_(None), Exam.end_at >= now)
    ).all()

    submissions = Submission.query.filter_by(student_id=current_user.id).order_by(Submission.id.desc()).all()
    taken_exam_ids = [s.exam_id for s in submissions]

    return render_template('student/dashboard.html', exams=available_exams, submissions=submissions, taken_exam_ids=taken_exam_ids)

@student_bp.route('/exam/<int:exam_id>/start', methods=['POST'])
def start_exam(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    
    # Check if already started/submitted
    existing_sub = Submission.query.filter_by(exam_id=exam.id, student_id=current_user.id).first()
    if existing_sub:
        if existing_sub.status == 'in_progress':
            return redirect(url_for('student.take_exam', submission_id=existing_sub.id))
        else:
            flash('You have already submitted this exam.', 'warning')
            return redirect(url_for('student.dashboard'))

    # Create new submission
    new_sub = Submission.create_for(exam, current_user.id)
    db.session.add(new_sub)
    db.session.flush()
    
    # Pre-create empty Answer objects for each question
    for q in exam.questions:
        ans = Answer(submission_id=new_sub.id, question_id=q.id)
        db.session.add(ans)
    
    db.session.commit()
    return redirect(url_for('student.take_exam', submission_id=new_sub.id))

@student_bp.route('/exam/take/<int:submission_id>')
def take_exam(submission_id):
    submission = Submission.query.get_or_404(submission_id)
    if submission.student_id != current_user.id:
        flash('Unauthorized.', 'danger')
        return redirect(url_for('student.dashboard'))
        
    if submission.status != 'in_progress':
        return redirect(url_for('student.view_result', submission_id=submission.id))
        
    if submission.seconds_remaining() <= 0:
        return submit_exam_internal(submission)

    return render_template('student/take_exam.html', submission=submission, exam=submission.exam)

@student_bp.route('/exam/<int:submission_id>/save', methods=['POST'])
def save_answers(submission_id):
    submission = Submission.query.get_or_404(submission_id)
    if submission.student_id != current_user.id or submission.status != 'in_progress':
        return jsonify({"status": "error", "message": "Invalid submission"}), 400
        
    if submission.seconds_remaining() <= 0:
        return jsonify({"status": "expired", "message": "Time is up"}), 400

    data = request.get_json()
    answers_data = data.get('answers', {})
    
    for q_id_str, val in answers_data.items():
        q_id = int(q_id_str)
        ans = Answer.query.filter_by(submission_id=submission.id, question_id=q_id).first()
        if ans:
            if isinstance(val, dict): # MCQ
                ans.selected_option = val.get('option')
            else: # Text
                ans.answer_text = val
                
    db.session.commit()
    return jsonify({"status": "success"})

@student_bp.route('/exam/<int:submission_id>/submit', methods=['POST'])
def submit_exam(submission_id):
    submission = Submission.query.get_or_404(submission_id)
    if submission.student_id != current_user.id:
        return redirect(url_for('student.dashboard'))
    return submit_exam_internal(submission)

def submit_exam_internal(submission):
    if submission.status == 'in_progress':
        submission.status = 'submitted'
        submission.submitted_at = datetime.now()
        
        # Auto-grade MCQs
        total = 0
        has_descriptive = False
        
        for ans in submission.answers:
            if ans.question.type == 'mcq':
                if ans.selected_option == ans.question.correct_option:
                    ans.final_score = ans.question.max_marks
                    ans.teacher_score = ans.question.max_marks # auto-approved for MCQ
                else:
                    ans.final_score = 0
                    ans.teacher_score = 0
                total += ans.final_score
            else:
                has_descriptive = True
                
        submission.total_score = total
        
        # If there are no descriptive questions, it's fully graded
        if not has_descriptive:
            submission.status = 'graded'
            
        db.session.commit()
        flash('Exam submitted successfully.', 'success')
        
    return redirect(url_for('student.view_result', submission_id=submission.id))

@student_bp.route('/exam/result/<int:submission_id>')
def view_result(submission_id):
    submission = Submission.query.get_or_404(submission_id)
    if submission.student_id != current_user.id:
        flash('Unauthorized.', 'danger')
        return redirect(url_for('student.dashboard'))
        
    return render_template('student/result.html', submission=submission)
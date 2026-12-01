import csv
from io import StringIO
from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask_login import login_required, current_user
from datetime import datetime
from extensions import db
from models import Exam, Question, User, Submission, Answer

teacher_bp = Blueprint('teacher', __name__, url_prefix='/teacher')

# Decorator to ensure only teachers can access these routes
@teacher_bp.before_request
@login_required
def require_teacher():
    if current_user.role != 'teacher':
        flash('Access denied. Teachers only.', 'danger')
        return redirect(url_for('auth.login'))

@teacher_bp.route('/dashboard')
def dashboard():
    exams = Exam.query.filter_by(created_by=current_user.id).order_by(Exam.id.desc()).all()
    
    total_exams = len(exams)
    # Get all submissions for this teacher's exams
    submissions = Submission.query.join(Exam).filter(Exam.created_by == current_user.id).all()
    total_submissions = len(submissions)
    pending_grading = sum(1 for s in submissions if s.status == 'submitted')
    
    # Data for Chart.js (Submissions per exam)
    chart_labels = [exam.title for exam in exams]
    chart_data = [len(exam.submissions) for exam in exams]

    return render_template('teacher/dashboard.html', 
                           exams=exams, 
                           total_exams=total_exams, 
                           total_submissions=total_submissions,
                           pending_grading=pending_grading,
                           chart_labels=chart_labels,
                           chart_data=chart_data)

@teacher_bp.route('/exam/create', methods=['GET', 'POST'])
def create_exam():
    if request.method == 'POST':
        title = request.form.get('title')
        subject_code = request.form.get('subject_code')
        duration = int(request.form.get('duration_minutes', 60))
        
        # Parse datetime inputs safely
        start_at_str = request.form.get('start_at')
        end_at_str = request.form.get('end_at')
        
        start_at = datetime.strptime(start_at_str, "%Y-%m-%dT%H:%M") if start_at_str else None
        end_at = datetime.strptime(end_at_str, "%Y-%m-%dT%H:%M") if end_at_str else None
        
        is_published = True if request.form.get('is_published') else False

        new_exam = Exam(
            title=title,
            subject_code=subject_code,
            duration_minutes=duration,
            start_at=start_at,
            end_at=end_at,
            is_published=is_published,
            created_by=current_user.id
        )
        db.session.add(new_exam)
        db.session.commit()
        
        flash('Exam created successfully. Now add questions.', 'success')
        return redirect(url_for('teacher.view_exam', exam_id=new_exam.id))
        
    return render_template('teacher/create_exam.html')

@teacher_bp.route('/exam/<int:exam_id>/edit', methods=['GET', 'POST'])
def edit_exam(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    if exam.created_by != current_user.id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('teacher.dashboard'))

    if request.method == 'POST':
        exam.title = request.form.get('title')
        exam.subject_code = request.form.get('subject_code')
        exam.duration_minutes = int(request.form.get('duration_minutes', 60))
        
        start_at_str = request.form.get('start_at')
        end_at_str = request.form.get('end_at')
        
        exam.start_at = datetime.strptime(start_at_str, "%Y-%m-%dT%H:%M") if start_at_str else None
        exam.end_at = datetime.strptime(end_at_str, "%Y-%m-%dT%H:%M") if end_at_str else None
        
        exam.is_published = True if request.form.get('is_published') else False

        db.session.commit()
        flash('Exam details updated successfully.', 'success')
        return redirect(url_for('teacher.view_exam', exam_id=exam.id))

    return render_template('teacher/edit_exam.html', exam=exam)

@teacher_bp.route('/exam/<int:exam_id>')
def view_exam(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    if exam.created_by != current_user.id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('teacher.dashboard'))
    return render_template('teacher/view_exam.html', exam=exam)

@teacher_bp.route('/exam/<int:exam_id>/add_question', methods=['POST'])
def add_question(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    if exam.created_by != current_user.id:
        return redirect(url_for('teacher.dashboard'))
    
    # Lock the exam if submissions exist
    if exam.submissions:
        flash('Cannot add questions. Students have already started or submitted this exam.', 'danger')
        return redirect(url_for('teacher.view_exam', exam_id=exam.id))

    q_type = request.form.get('type')
    text = request.form.get('text')
    max_marks = int(request.form.get('max_marks', 1))
    
    # Calculate next order number
    order_no = len(exam.questions) + 1

    new_q = Question(
        order_no=order_no,
        type=q_type,
        text=text,
        max_marks=max_marks
    )
    
    # Explicitly append to the relationship so the in-memory list updates
    exam.questions.append(new_q)

    if q_type == 'mcq':
        new_q.option_a = request.form.get('option_a')
        new_q.option_b = request.form.get('option_b')
        new_q.option_c = request.form.get('option_c')
        new_q.option_d = request.form.get('option_d')
        new_q.correct_option = request.form.get('correct_option')
    else:
        new_q.model_answer = request.form.get('model_answer')
        new_q.rubric = request.form.get('rubric')

    db.session.add(new_q)
    db.session.flush() # Flush to get the question into the session before recalculating
    
    exam.recalculate_total_marks()
    db.session.commit()

    flash('Question added successfully.', 'success')
    return redirect(url_for('teacher.view_exam', exam_id=exam.id))

@teacher_bp.route('/exam/<int:exam_id>/delete_question/<int:question_id>', methods=['POST'])
def delete_question(exam_id, question_id):
    question = Question.query.get_or_404(question_id)
    exam = Exam.query.get_or_404(exam_id)
    
    if exam.created_by != current_user.id:
        return redirect(url_for('teacher.dashboard'))
    
    # Lock the exam if submissions exist
    if exam.submissions:
        flash('Cannot delete questions. Students have already started or submitted this exam.', 'danger')
        return redirect(url_for('teacher.view_exam', exam_id=exam.id))


    db.session.delete(question)
    db.session.flush()
    exam.recalculate_total_marks()
    db.session.commit()

    flash('Question deleted.', 'info')
    return redirect(url_for('teacher.view_exam', exam_id=exam.id))

@teacher_bp.route('/exam/<int:exam_id>/submissions')
def view_submissions(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    if exam.created_by != current_user.id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('teacher.dashboard'))
    
    # Get all submissions for this exam, ordered by student name
    submissions = Submission.query.filter_by(exam_id=exam.id).join(User).order_by(User.name).all()
    return render_template('teacher/submissions.html', exam=exam, submissions=submissions)

@teacher_bp.route('/grade/<int:submission_id>', methods=['GET', 'POST'])
def grade_submission(submission_id):
    submission = Submission.query.get_or_404(submission_id)
    exam = submission.exam
    
    if exam.created_by != current_user.id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('teacher.dashboard'))

    if request.method == 'POST':
        total_score = 0.0
        
        for ans in submission.answers:
            # Read the score and feedback from the form
            score_str = request.form.get(f'score_{ans.id}')
            feedback = request.form.get(f'feedback_{ans.id}', '')
            
            if score_str:
                score = float(score_str)
                # Ensure score doesn't exceed max marks
                score = min(score, ans.question.max_marks)
                ans.teacher_score = score
                ans.final_score = score
            else:
                # Fallback to AI/auto score if empty (e.g., MCQ)
                ans.final_score = ans.teacher_score if ans.teacher_score is not None else 0.0
                
            ans.teacher_feedback = feedback
            total_score += ans.final_score
            
        submission.total_score = total_score
        submission.status = 'graded'
        db.session.commit()
        
        flash('Submission graded successfully.', 'success')
        return redirect(url_for('teacher.view_submissions', exam_id=exam.id))

    return render_template('teacher/grade_submission.html', submission=submission)

@teacher_bp.route('/exam/<int:exam_id>/export_csv')
def export_submissions_csv(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    if exam.created_by != current_user.id:
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('teacher.dashboard'))

    submissions = Submission.query.filter_by(exam_id=exam.id).join(User).order_by(User.name).all()
    
    # Create an in-memory CSV file
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['Student Name', 'Email', 'Submitted At', 'Status', 'Score', 'Total Marks'])
    
    for sub in submissions:
        submitted_at = sub.submitted_at.strftime('%Y-%m-%d %H:%M') if sub.submitted_at else 'N/A'
        cw.writerow([sub.student.name, sub.student.email, submitted_at, sub.status, sub.total_score, exam.total_marks])
        
    output = si.getvalue()
    
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename=results_{exam.subject_code}.csv"}
    )
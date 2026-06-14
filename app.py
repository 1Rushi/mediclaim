from flask import Flask, render_template, request, redirect, session, jsonify
import psycopg2, psycopg2.extras
import os
from config import DB_CONFIG
from flask import send_from_directory
from werkzeug.utils import secure_filename



app = Flask(__name__)
app.secret_key = "mysecret"


def get_db_connection():
    conn = psycopg2.connect(
        host="localhost",
        database="mediclaim",   # <--- CHANGE TO YOUR DB NAME (e.g., mediclaim_db)
        user="postgres",           # <--- YOUR POSTGRES USERNAME
        password="pass123",   # <--- YOUR POSTGRES PASSWORD
        port="5432"
    )
    return conn

UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

def get_conn():
    return psycopg2.connect(**DB_CONFIG)



@app.route("/check-claim", methods=["POST"])
def check_claim():
    claim_number = request.form["claim_number"]
    policy_number = request.form["policy_number"]

    api_response = get_claim_status(claim_number, policy_number)

    return render_template("claim_result.html", data=api_response)


# --- MESSAGING ROUTES ---

@app.route('/send_message', methods=['POST'])
def send_message():
    if "user_id" not in session:
        return jsonify({"status": "error"}), 403
    data = request.json
    sender_id = session["user_id"]
    receiver_id = data.get("receiver_id")
    content = data.get("content")
    
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('INSERT INTO "Mediclaim_messages" (sender_id, receiver_id, content, is_read) VALUES (%s, %s, %s, %s)',
                (sender_id, receiver_id, content, False))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"status": "success"})

@app.route('/get_messages/<int:other_user_id>')
def get_messages(other_user_id):
    if "user_id" not in session:
        return jsonify([]), 403
    my_id = session["user_id"]
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    cur.execute("""
        SELECT * FROM "Mediclaim_messages"
        WHERE (sender_id = %s AND receiver_id = %s) 
        OR (sender_id = %s AND receiver_id = %s)
        ORDER BY timestamp ASC
    """, (my_id, other_user_id, other_user_id, my_id))
    msgs = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify([dict(m) for m in msgs])

# --- AUTH ROUTES ---

@app.route('/')
def home():
    return render_template("login.html")

@app.route('/admin-login')
def admin_login():
    return render_template("admin/admin_login.html")

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)",
                        (name, email, password, "employee"))
            conn.commit()
            cur.close()
            conn.close()
            return redirect('/login')
        except Exception as e:
            return str(e)
    return render_template('register.html')


# @app.route('/login', methods=['GET', 'POST'])
# def login():
#     if request.method == "POST":
#         email = request.form.get("email")
#         password = request.form.get("password")
        
#         conn = get_conn()
#         cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
#         cur.execute("SELECT * FROM users WHERE email=%s AND password=%s", (email, password))
#         user = cur.fetchone()
#         cur.close(); conn.close()
        
#         if user:
#             # THIS IS THE KEY FIX
#             session.clear() 
            
#             session["user_id"] = user["id"]
#             session["name"] = user["name"] # This gets the real name from DB
#             session["role"] = user["role"]
            
#             if user["role"] == "admin":
#                 return redirect('/admin-dashboard')
                
#             else:
#                 return redirect('/employee-dashboard')
#         else:
#             return "Invalid login"
            
#     return render_template('login.html')
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == "POST":

        email = request.form.get("email")
        password = request.form.get("password")

        print(f"Login attempt - Email: {email}, Password: {password}")

        conn = get_conn()

        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)

        # First check if email exists
        cur.execute("SELECT * FROM users WHERE email=%s", (email,))
        email_check = cur.fetchone()
        print(f"Email check result: {email_check}")

        # Then check with both email and password
        cur.execute(
            "SELECT * FROM users WHERE email=%s AND password=%s",
            (email, password)
        )

        user = cur.fetchone()

        cur.close()
        conn.close()

        print(f"User found with credentials: {user}")

        if user:

            # Clear old session
            session.clear()

            # Store session data
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]

            print(f"Session set - user_id: {user['id']}, name: {user['name']}, role: {user['role']}")

            # =========================
            # ROLE BASED LOGIN
            # =========================

            if user["role"] == "admin":
                print("Redirecting to admin dashboard")
                return redirect('/admin-dashboard')

            elif user["role"] == "account":
                print("Redirecting to account dashboard")
                return redirect('/account-dashboard')

            else:
                print("Redirecting to employee dashboard")
                return redirect('/employee-dashboard')

        else:
            if email_check:
                print("Email exists but password is incorrect")
                return "Invalid password"
            else:
                print("Email not found in database")
                return "Invalid email or password"

    return render_template('login.html')

# --- CLAIM ROUTES ---
@app.route('/apply-claim', methods=['GET', 'POST'])
def apply_claim():
    if "user_id" not in session:
        return redirect("/")

    if request.method == "POST":
        # Capture all form fields
        full_name = request.form.get("full_name")
        policy_no = request.form.get("policy_no")
        age = request.form.get("age")
        dob = request.form.get("dob")
        claim_type = request.form.get("claim_type")
        amount = request.form.get("amount")
        description = request.form.get("description")
        hospital = request.form.get("hospital")

        # Handle "Other" hospital
        if hospital == "Other":
            hospital = request.form.get("hospital_other")

        # File Upload Logic
        files = request.files.getlist("document")
        saved_files = []

        for file in files:
            if file and file.filename != "":
                filename = secure_filename(file.filename)
                # Ensure filename is unique or handle overwrites
                file_path = os.path.join(UPLOAD_FOLDER, filename)
                file.save(file_path)
                saved_files.append(filename)

        filename_str = ",".join(saved_files) if saved_files else None

        # Database Insertion
        # Note: Ensure your 'claims' table has these columns!
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO "Mediclaim_claims"
                (user_id, full_name, policy_no, age, dob, claim_type, amount, description, hospital, document_path, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (session["user_id"], full_name, policy_no, age, dob, claim_type, amount, description, hospital, filename_str, "Pending"))
            
            conn.commit()
            cur.close()
            conn.close()
        except Exception as e:
            print(f"Database Error: {e}")
            return "An error occurred while saving your claim.", 500

        return redirect('/employee-dashboard')

    return render_template("apply_claim.html")



@app.route('/employee-dashboard')
def employee_dashboard():
    if "user_id" not in session:
        return redirect('/')
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    cur.execute("SELECT id FROM users WHERE role='admin' LIMIT 1")
    admin_data = cur.fetchone()
    admin_id = admin_data['id'] if admin_data else 0
    cur.execute('SELECT * FROM "Mediclaim_claims" WHERE user_id = %s ORDER BY id DESC', (session["user_id"],))
    claims = cur.fetchall()
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE user_id=%s AND status=\'Approved\'', (session["user_id"],))
    app_count = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE user_id=%s AND status=\'Pending\'', (session["user_id"],))
    pen_count = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE user_id=%s AND status=\'Rejected\'', (session["user_id"],))
    rej_count = cur.fetchone()[0]
    cur.close()
    conn.close()
    return render_template("employee_dashboard.html", name=session["name"], claims=claims, 
                           approved_count=app_count, pending_count=pen_count, rejected_count=rej_count, admin_id=admin_id)

@app.route('/admin-dashboard')
def admin_dashboard():
    if "user_id" not in session:
        return redirect('/')
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    cur.execute("""
        SELECT c.*, u.name, u.id AS emp_user_id 
        FROM "Mediclaim_claims" c
        JOIN users u ON c.user_id = u.id 
        ORDER BY c.id DESC
    """)
    claims = cur.fetchall()
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE status=\'Approved\'')
    app_count = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE status=\'Pending\'')
    pen_count = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE status=\'Rejected\'')
    rej_count = cur.fetchone()[0]
    cur.close()
    conn.close()
    return render_template("admin/admin_dashboard.html", claims=claims, 
                           approved_count=app_count, pending_count=pen_count, rejected_count=rej_count)

# --- REMARK UPDATE ---

@app.route('/update-remark', methods=['POST'])
def update_remark():
    claim_id = request.form.get('claim_id')
    remark = request.form.get('remark')
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('UPDATE "Mediclaim_claims" SET remark = %s WHERE id = %s', (remark, claim_id))
    conn.commit()
    cur.close()
    conn.close()
    return redirect('/admin-dashboard')



@app.route('/reupload-document/<int:claim_id>', methods=['POST'])
def reupload_document(claim_id):
    if "user_id" not in session:
        return redirect('/')

    # Handle multiple files
    files = request.files.getlist('document')
    saved_files = []

    for file in files:
        if file and file.filename != '':
            filename = secure_filename(f"revised_{claim_id}_{file.filename}")
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            saved_files.append(filename)

    if saved_files:
        filename_str = ",".join(saved_files)
        conn = get_conn()
        cur = conn.cursor()
        
        # Update the document_path with the new comma-separated string
        cur.execute("""
            UPDATE "Mediclaim_claims"
            SET document_path = %s 
            WHERE id = %s AND user_id = %s
        """, (filename_str, claim_id, session["user_id"]))
        
        conn.commit()
        cur.close()
        conn.close()
        
    return redirect('/employee-dashboard')
    
@app.route('/terms')
def terms_and_conditions():
    # This renders the terms.html file from your /templates folder
    return render_template('terms.html')


@app.route('/claim-status')
def claim_status():
    # Pass data=None so the template knows there is no result to show yet
    return render_template('claim_status.html', data=None)


@app.route('/admin-policies')
def admin_policies():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # --- PASTE THE NEW QUERY HERE ---
    cur.execute("""
        SELECT 
            u.id as emp_id, 
            u.name as emp_name,
            100000 as total_limit,  
            COALESCE(SUM(CASE WHEN c.status = 'Approved' THEN c.amount ELSE 0 END), 0) as used_amount
        FROM users u
        LEFT JOIN "Mediclaim_claims" c ON u.id = c.user_id
        WHERE u.role = 'employee'
        GROUP BY u.id, u.name
    """)
    # ---------------------------------

    rows = cur.fetchall()
    
    # This part processes the math for your progress bars
    policies = []
    for row in rows:
        total = float(row['total_limit'])
        used = float(row['used_amount'])
        remaining = total - used
        # Calculate percentage for the gold bar
        percent = (used / total * 100) if total > 0 else 0
        
        policies.append({
            'emp_id': row['emp_id'],
            'emp_name': row['emp_name'],
            'total_limit': total,
            'used_amount': used,
            'remaining': remaining,
            'used_percent': percent
        })

    cur.close()
    conn.close()
    return render_template('admin/admin_policies.html', policies=policies)

@app.route('/helpdesk')
def helpdesk():
    return render_template('helpdesk.html')

@app.route('/my-policy')
def my_policy():
    if "user_id" not in session:
        return redirect('/')
        
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # 1. Total Policy Limit (Static example: 50,000)
    total_limit = 100000.00
    
    # 2. Get Sum of Approved Claims
    cur.execute('SELECT SUM(amount) FROM "Mediclaim_claims" WHERE user_id = %s AND status = \'Approved\'', (session["user_id"],))
    used_amount = cur.fetchone()[0] or 0.0
    
    remaining_balance = total_limit - float(used_amount)
    # Calculate percentage for the progress bar
    used_percent = (float(used_amount) / total_limit) * 100
    
    cur.close(); conn.close()
    
    return render_template("my_policy.html", 
                           name=session["name"],
                           total_limit=total_limit,
                           used_amount=used_amount,
                           remaining_balance=remaining_balance,
                           used_percent=used_percent)

@app.route('/account-dashboard')
def account_dashboard():
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
    
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # Get pending claims (approved but not paid)
    cur.execute("""
        SELECT c.*, u.name as employee_name, u.email
        FROM "Mediclaim_claims" c
        JOIN users u ON c.user_id = u.id
        WHERE c.status = 'Approved'
        ORDER BY c.id DESC
    """)
    pending_claims = cur.fetchall()
    
    # Get paid claims (you may need to add a payment_status column or track this differently)
    cur.execute("""
        SELECT c.*, u.name as employee_name, u.email
        FROM "Mediclaim_claims" c
        JOIN users u ON c.user_id = u.id
        WHERE c.status = 'Approved'
        ORDER BY c.id DESC
        LIMIT 10
    """)
    recent_claims = cur.fetchall()
    
    # Statistics
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE status=\'Approved\'')
    approved_count = cur.fetchone()[0]
    
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_claims" WHERE status=\'Pending\'')
    pending_count = cur.fetchone()[0]
    
    cur.execute('SELECT COALESCE(SUM(amount), 0) FROM "Mediclaim_claims" WHERE status=\'Approved\'')
    total_amount = cur.fetchone()[0]
    
    cur.execute('SELECT COALESCE(SUM(amount), 0) FROM "Mediclaim_claims" WHERE status=\'Pending\'')
    pending_amount = cur.fetchone()[0]
    
    # Hold statistics from mediclaim_payments table
    cur.execute('SELECT COUNT(*) FROM "mediclaim_payments" WHERE action=\'Hold\'')
    hold_count = cur.fetchone()[0] or 0
    
    cur.execute('SELECT COALESCE(SUM(amount), 0) FROM "mediclaim_payments" WHERE action=\'Hold\'')
    hold_amount = cur.fetchone()[0] or 0
    
    cur.close()
    conn.close()
    
    return render_template("account/account_dashboard.html",
                          name=session.get("name"),
                          pending_claims=pending_claims,
                          recent_claims=recent_claims,
                          approved_count=approved_count,
                          pending_count=pending_count,
                          total_amount=total_amount,
                          pending_amount=pending_amount,
                          hold_count=hold_count,
                          hold_amount=hold_amount)


@app.route('/account-all-payments')
def account_all_payments():
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
    
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # Get all paid claims from mediclaim_payments table
    cur.execute("""
        SELECT mp.*, c.claim_type, u.name as employee_name, u.email
        FROM "mediclaim_payments" mp
        JOIN "Mediclaim_claims" c ON mp.claim_id = c.id
        JOIN users u ON c.user_id = u.id
        WHERE mp.action = 'Paid'
        ORDER BY mp.action_date DESC
    """)
    all_payments = cur.fetchall()
    
    cur.close()
    conn.close()
    
    return render_template("account/account_all_payments.html",
                          name=session.get("name"),
                          all_payments=all_payments)


@app.route('/account-approved-claims')
def account_approved_claims():
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
    
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # Get all approved claims
    cur.execute("""
        SELECT c.*, u.name as employee_name, u.email
        FROM "Mediclaim_claims" c
        JOIN users u ON c.user_id = u.id
        WHERE c.status = 'Approved'
        ORDER BY c.id DESC
    """)
    approved_claims = cur.fetchall()
    
    cur.close()
    conn.close()
    
    return render_template("account/account_approved_claims.html",
                          name=session.get("name"),
                          approved_claims=approved_claims)


@app.route('/account-payment-reports')
def account_payment_reports():
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
    
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # Get payment statistics
    cur.execute("""
        SELECT 
            mp.action,
            COUNT(*) as count,
            COALESCE(SUM(mp.amount), 0) as total_amount
        FROM "mediclaim_payments" mp
        GROUP BY mp.action
    """)
    payment_stats = cur.fetchall()
    
    # Get monthly payment data
    cur.execute("""
        SELECT 
            DATE_TRUNC('month', mp.action_date) as month,
            COUNT(*) as count,
            COALESCE(SUM(mp.amount), 0) as total_amount
        FROM "mediclaim_payments" mp
        GROUP BY DATE_TRUNC('month', mp.action_date)
        ORDER BY month DESC
        LIMIT 12
    """)
    monthly_data = cur.fetchall()
    
    cur.close()
    conn.close()
    
    return render_template("account/account_payment_reports.html",
                          name=session.get("name"),
                          payment_stats=payment_stats,
                          monthly_data=monthly_data)

@app.route('/finance-dashboard')
def finance_dashboard():
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
        
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # 1. Total Payout (Sum of all Approved)
    cur.execute('SELECT SUM(amount) FROM "Mediclaim_claims" WHERE status = \'Approved\'')
    total_payout = cur.fetchone()[0] or 0.0
    
    # 2. Pending Liability (Sum of all Pending)
    cur.execute('SELECT SUM(amount) FROM "Mediclaim_claims" WHERE status = \'Pending\'')
    pending_liability = cur.fetchone()[0] or 0.0
    
    # 3. Monthly Trend (Simple count of claims this month)
    cur.execute("SELECT COUNT(*) FROM \"Mediclaim_claims\" WHERE date_part('month', created_at) = date_part('month', CURRENT_DATE)")
    monthly_count = cur.fetchone()[0] or 0
    
    # 4. Recent High-Value Claims
    cur.execute("""
        SELECT c.*, u.name 
        FROM "Mediclaim_claims" c
        JOIN users u ON c.user_id = u.id 
        WHERE c.status = 'Approved' 
        ORDER BY c.amount DESC LIMIT 5
    """)
    top_claims = cur.fetchall()
    
    cur.close(); conn.close()
    
    return render_template("finance_dashboard.html", 
                           total_payout=total_payout, 
                           pending_liability=pending_liability,
                           monthly_count=monthly_count,
                           top_claims=top_claims)

@app.route('/update-claim/<int:id>/<status>')
def update_claim(id, status):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute('UPDATE "Mediclaim_claims" SET status=%s WHERE id=%s', (status, id))
    conn.commit()
    cur.close()
    conn.close()
    return redirect('/admin-dashboard')

@app.route('/account-action/<int:claim_id>/<action>', methods=['POST'])
def account_action(claim_id, action):
    if "user_id" not in session or session.get('role') != 'account':
        return jsonify({"success": False, "message": "Unauthorized"}), 403
    
    try:
        conn = get_conn()
        cur = conn.cursor()
        
        # Create mediclaim_payments table if it doesn't exist
        cur.execute('''
            CREATE TABLE IF NOT EXISTS "mediclaim_payments" (
                id SERIAL PRIMARY KEY,
                claim_id INTEGER REFERENCES "Mediclaim_claims"(id),
                action VARCHAR(50),
                amount DECIMAL(10,2),
                account_officer_id INTEGER,
                action_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status VARCHAR(50) DEFAULT 'Completed'
            )
        ''')
        conn.commit()
        print(f"Table created/verified for claim {claim_id}")
        
        # Get claim details
        cur.execute('SELECT amount, user_id FROM "Mediclaim_claims" WHERE id=%s', (claim_id,))
        claim_data = cur.fetchone()
        
        if claim_data:
            amount = claim_data[0]
            user_id = claim_data[1]
            account_officer_id = session.get('user_id')
            print(f"Claim data found: amount={amount}, user_id={user_id}, officer_id={account_officer_id}")
            
            # Insert payment record into mediclaim_payments table
            cur.execute('''
                INSERT INTO "mediclaim_payments" 
                (claim_id, action, amount, account_officer_id, action_date, status)
                VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP, %s)
            ''', (claim_id, action, amount, account_officer_id, action))
            conn.commit()
            print(f"Payment record inserted: claim_id={claim_id}, action={action}")
            
            # Also update the claim with the account action for display purposes
            try:
                cur.execute('ALTER TABLE "Mediclaim_claims" ADD COLUMN IF NOT EXISTS account_action VARCHAR(50)')
                conn.commit()
            except:
                pass
            
            cur.execute('UPDATE "Mediclaim_claims" SET account_action=%s WHERE id=%s', (action, claim_id))
            conn.commit()
            print(f"Claim updated with action: {action}")
        else:
            print(f"Claim not found with id: {claim_id}")
        
        cur.close()
        conn.close()
        
        return jsonify({"success": True, "message": f"Claim marked as {action}"})
    except Exception as e:
        print(f"Error in account_action: {str(e)}")
        return jsonify({"success": False, "message": str(e)}), 500


@app.route('/update-account-action', methods=['POST'])
def update_account_action():
    if "user_id" not in session or session.get('role') != 'account':
        return jsonify({"success": False, "message": "Unauthorized"}), 403
    
    try:
        claim_id = request.form.get('claim_id')
        new_action = request.form.get('new_action')
        
        conn = get_conn()
        cur = conn.cursor()
        
        # Update the action in mediclaim_payments table
        cur.execute('''
            UPDATE "mediclaim_payments" 
            SET action=%s, action_date=CURRENT_TIMESTAMP
            WHERE claim_id=%s
        ''', (new_action, claim_id))
        conn.commit()
        print(f"Payment record updated: claim_id={claim_id}, new_action={new_action}")
        
        # Also update the claim with the new account action
        try:
            cur.execute('ALTER TABLE "Mediclaim_claims" ADD COLUMN IF NOT EXISTS account_action VARCHAR(50)')
            conn.commit()
        except:
            pass
        
        cur.execute('UPDATE "Mediclaim_claims" SET account_action=%s WHERE id=%s', (new_action, claim_id))
        conn.commit()
        print(f"Claim updated with new action: {new_action}")
        
        cur.close()
        conn.close()
        
        return redirect('/account-dashboard')
    except Exception as e:
        print(f"Error in update_account_action: {str(e)}")
        return str(e), 500


@app.route('/account-claim-details/<int:claim_id>')
def account_claim_details(claim_id):
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
    
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # Get claim details with employee information
    cur.execute("""
        SELECT c.*, u.name as employee_name, u.email as employee_email
        FROM "Mediclaim_claims" c
        JOIN users u ON c.user_id = u.id
        WHERE c.id = %s
    """, (claim_id,))
    claim = cur.fetchone()
    
    # Get payment details if exists
    cur.execute("""
        SELECT * FROM "mediclaim_payments" 
        WHERE claim_id = %s
        ORDER BY action_date DESC
        LIMIT 1
    """, (claim_id,))
    payment = cur.fetchone()
    
    cur.close()
    conn.close()
    
    if not claim:
        return "Claim not found", 404
    
    return render_template("account/account_claim_details.html",
                          name=session.get("name"),
                          claim=claim,
                          payment=payment)


@app.route('/account-all-claims')
def account_all_claims():
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
    
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    
    # Get all claims with employee information
    cur.execute("""
        SELECT c.*, u.name as employee_name, u.email as employee_email
        FROM "Mediclaim_claims" c
        JOIN users u ON c.user_id = u.id
        ORDER BY c.id DESC
    """)
    all_claims = cur.fetchall()
    
    cur.close()
    conn.close()
    
    return render_template("account/account_all_claims.html",
                          name=session.get("name"),
                          all_claims=all_claims)


@app.route('/check_unread')
def check_unread():
    if "user_id" not in session:
        return jsonify({"unread_count": 0})
    
    my_id = session["user_id"]
    conn = get_conn()
    cur = conn.cursor()
    # Count messages where I am the receiver and they haven't been read
    cur.execute('SELECT COUNT(*) FROM "Mediclaim_messages" WHERE receiver_id = %s AND is_read = FALSE', (my_id,))
    count = cur.fetchone()[0]
    cur.close(); conn.close()
    return jsonify({"unread_count": count})

@app.route('/check_unread_all')
def check_unread_all():
    if "user_id" not in session:
        return jsonify([])
    
    my_id = session["user_id"]
    conn = get_conn()
    cur = conn.cursor()
    
    # Get a unique list of sender_ids who have sent unread messages to the Admin
    cur.execute('SELECT DISTINCT sender_id FROM "Mediclaim_messages" WHERE receiver_id = %s AND is_read = FALSE', (my_id,))
    rows = cur.fetchall()
    
    cur.close(); conn.close()
    
    # Return a simple list like [2, 5, 9]
    return jsonify([row[0] for row in rows])

@app.route('/mark_read/<int:other_id>', methods=['POST'])
def mark_read(other_id):
    if "user_id" not in session:
        return jsonify({"status": "error"}), 403
    
    my_id = session["user_id"]
    conn = get_conn()
    cur = conn.cursor()
    # Update messages sent BY the other person TO me
    cur.execute('UPDATE "Mediclaim_messages" SET is_read = TRUE WHERE sender_id = %s AND receiver_id = %s', (other_id, my_id))
    conn.commit()
    cur.close(); conn.close()
    return jsonify({"status": "success"})





# ======================================================
# ACCOUNT DASHBOARD SUMMARY API
# ======================================================

@app.route('/api/account/dashboard-summary', methods=['GET'])
def account_dashboard_summary():
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Pending Payments
        cur.execute("""
            SELECT 
                COUNT(*) AS pending_count,
                COALESCE(SUM(approved_amount), 0) AS pending_amount
            FROM payments
            WHERE payment_status = 'pending'
        """)
        pending = cur.fetchone()

        # Paid This Month
        cur.execute("""
            SELECT 
                COUNT(*) AS paid_count,
                COALESCE(SUM(approved_amount), 0) AS paid_amount
            FROM payments
            WHERE payment_status = 'paid'
            AND DATE_TRUNC('month', paid_date) = DATE_TRUNC('month', CURRENT_DATE)
        """)
        paid = cur.fetchone()

        # Total Claims
        cur.execute("""
            SELECT 
                COUNT(*) AS total_claims,
                COALESCE(SUM(approved_amount), 0) AS total_claim_amount
            FROM payments
        """)
        total = cur.fetchone()

        # Hold Payments
        cur.execute("""
            SELECT 
                COUNT(*) AS hold_count,
                COALESCE(SUM(approved_amount), 0) AS hold_amount
            FROM payments
            WHERE payment_status = 'hold'
        """)
        hold = cur.fetchone()

        cur.close()
        conn.close()

        return jsonify({
            "success": True,
            "summary": {
                "pending_payments": pending,
                "paid_this_month": paid,
                "total_claims": total,
                "hold_payments": hold
            }
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# ======================================================
# PAYMENT QUEUE API
# ======================================================

@app.route('/api/account/payment-queue', methods=['GET'])
def payment_queue():

    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        cur.execute("""
            SELECT 
                p.id,
                p.claim_id,
                p.user_id,
                p.approved_amount,
                p.payment_status,
                p.paid_date,
                c.employee_name,
                c.department,
                c.approved_date
            FROM payments p
            JOIN claims c ON p.claim_id = c.claim_id
            WHERE p.payment_status = 'pending'
            ORDER BY c.approved_date DESC
        """)

        payments = cur.fetchall()

        cur.close()
        conn.close()

        return jsonify({
            "success": True,
            "payments": payments
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# ======================================================
# RECENT PAYMENTS API
# ======================================================

@app.route('/api/account/recent-payments', methods=['GET'])
def recent_payments():

    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        cur.execute("""
            SELECT 
                p.id,
                p.claim_id,
                p.user_id,
                p.approved_amount,
                p.payment_status,
                p.transaction_id,
                p.payment_method,
                p.paid_date,
                c.employee_name,
                c.department
            FROM payments p
            JOIN claims c ON p.claim_id = c.claim_id
            WHERE p.payment_status = 'paid'
            ORDER BY p.paid_date DESC
            LIMIT 10
        """)

        payments = cur.fetchall()

        cur.close()
        conn.close()

        return jsonify({
            "success": True,
            "recent_payments": payments
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# ======================================================
# PROCESS PAYMENT API
# ======================================================

@app.route('/api/account/process-payment/<int:payment_id>', methods=['PUT'])
def process_payment(payment_id):

    try:
        data = request.json

        transaction_id = data.get("transaction_id")
        payment_method = data.get("payment_method")

        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            UPDATE payments
            SET 
                payment_status = 'paid',
                transaction_id = %s,
                payment_method = %s,
                paid_date = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (
            transaction_id,
            payment_method,
            payment_id
        ))

        conn.commit()

        cur.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Payment processed successfully"
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


# ======================================================
# HOLD PAYMENT API
# ======================================================

@app.route('/api/account/hold-payment/<int:payment_id>', methods=['PUT'])
def hold_payment(payment_id):

    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            UPDATE payments
            SET payment_status = 'hold'
            WHERE id = %s
        """, (payment_id,))

        conn.commit()

        cur.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Payment moved to hold"
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "message": str(e)
        }), 500



@app.route('/account-policies')
def account_policies():
    if "user_id" not in session or session.get('role') != 'account':
        return redirect('/')
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)

    cur.execute("""
        SELECT 
            u.id   AS emp_id,
            u.name AS emp_name,
            100000 AS total_limit,
            COALESCE(SUM(CASE WHEN c.status = 'Approved' THEN c.amount ELSE 0 END), 0) AS used_amount
        FROM users u
        LEFT JOIN "Mediclaim_claims" c ON u.id = c.user_id
        WHERE u.role = 'employee'
        GROUP BY u.id, u.name
    """)
    rows = cur.fetchall()
    policies = []
    for row in rows:
        total = float(row['total_limit'])
        used = float(row['used_amount'])
        remaining = total - used
        percent = (used / total * 100) if total > 0 else 0
        policies.append({
            'emp_id': row['emp_id'],
            'emp_name': row['emp_name'],
            'total_limit': total,
            'used_amount': used,
            'remaining': remaining,
            'used_percent': percent
        })
    cur.close()
    conn.close()
    return render_template('account/account_policies.html', policies=policies)





if __name__ == "__main__":
    app.run(debug=True)
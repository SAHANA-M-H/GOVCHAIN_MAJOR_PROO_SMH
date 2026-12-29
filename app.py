from flask import Flask, jsonify, render_template_string, request, redirect, session, send_from_directory
from blockchain import Blockchain, GovernmentProject, Contractor
from xray_detector import XRayDetector
from sklearn.ensemble import IsolationForest
import numpy as np
import os
import sys
from werkzeug.utils import secure_filename
sys.path.append(os.path.join(os.path.dirname(__file__), "SSS-"))
import image as image_module
import datetime
from flask_socketio import SocketIO
import uuid

app = Flask(__name__)
app.secret_key = "supersecretkey"

# Initialize Socket.IO for real-time updates
socketio = SocketIO(app, cors_allowed_origins="*")

# ---------------------------
# GLOBAL SYSTEM STORAGE
# ---------------------------
blockchain = Blockchain()
xray_detector = XRayDetector()

# NEW: Scan storage
scans = {}  # { scan_id: {status, detections, risk_score, timestamp, images} }
scan_alerts = {}  # { scan_id: {level, message, action} }

projects = {}
contractors = {}
payment_history = {}

# Add available contractors for dropdown (dummy entries)
available_contractors = [
    "Dummy Contractor Ltd",
    "Acme Infra Pvt Ltd",
    "Bluebridge Constructions",
    "Greenfield Builders",
    "Sunrise Engineering Co",
    "MetroCore Contractors"
]

# directory for uploads
UPLOAD_ROOT = "/tmp/uploads" if os.environ.get("VERCEL") else os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_ROOT, exist_ok=True)
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif"}

# store funding requests: { project_id: { status: "pending|approved|denied", before: filename, after: filename, requested_by: str } }
funding_requests = {}

# NEW: top-up requests storage (list per project)
fund_requests = {}  # { project_id: [ {id, amount, message, status, requested_by, ts}, ... ] }

# NEW: quotations storage (list per project)
quotations = {}     # { project_id: [ {id, company_name, items, subtotal, gst_percent, gst_amount, other_charges, total_cost, validity_period, terms, status, submitted_by, ts}, ... ] }

# store work logs and ratings per project
work_logs = {}      # { project_id: [ { milestone, completed_at (iso), days_taken } ] }
ratings = {}        # { project_id: [ {score:int, comment:str, ts:iso} ] }

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT

# ---------------------------
# USERS
# ---------------------------
users = {
    "gov": {"password": "gov123", "role": "government"},
    "contractor": {"password": "contract123", "role": "contractor"},
    "public": {"password": "public123", "role": "public"}
}

# ---------------------------
# AI FRAUD DETECTION
# ---------------------------
def detect_fraud(project_id, new_data):
    history = payment_history.get(project_id, [])

    # Need minimum history for training
    if len(history) < 5:
        return False

    data = np.array(history)

    model = IsolationForest(contamination=0.15, random_state=42)
    model.fit(data)

    new_sample = np.array(new_data).reshape(1, -1)
    prediction = model.predict(new_sample)

    return prediction[0] == -1


# ---------------------------
# LOGIN
# ---------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    login_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Login — Transparency Dashboard</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root{ --bg1:#0f172a; --bg2:#06202f; --accent:#7dd3fc; --accent-2:#7c3aed; --glass: rgba(255,255,255,0.04); }
            html,body{height:100%;}
            body { font-family: 'Inter', 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: radial-gradient(1200px 600px at 10% 10%, rgba(124,58,237,0.12), transparent), radial-gradient(900px 400px at 90% 90%, rgba(34,197,94,0.08), transparent), linear-gradient(180deg,var(--bg1),var(--bg2)); display:flex; align-items:center; justify-content:center; margin:0; }
            .scene { width:100%; max-width:980px; padding:28px; box-sizing:border-box; }
            .card { background: linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:16px; padding:28px; box-shadow: 0 10px 30px rgba(2,6,23,0.6), inset 0 1px 0 rgba(255,255,255,0.02); display:flex; gap:20px; align-items:center; }
            .left { flex:1; color: #e6f6ff; }
            .brand { font-weight:800; font-size:20px; margin-bottom:6px; }
            .subtitle { color:rgba(230,246,255,0.8); margin-bottom:18px; }
            .roles { display:flex; gap:10px; margin-bottom:16px; }
            .role-btn { flex:1; padding:10px 12px; border-radius:10px; border:1px solid transparent; cursor:pointer; background:transparent; color:rgba(230,246,255,0.9); transition: all 220ms ease; position:relative; overflow:hidden; }
            .role-btn::after { content:''; position:absolute; inset:0; border-radius:10px; box-shadow: 0 0 18px rgba(125,211,252,0); transition:box-shadow 220ms ease; }
            .role-btn:hover::after { box-shadow: 0 6px 28px rgba(125,211,252,0.06); }
            .role-btn.active { background: linear-gradient(90deg, rgba(125,211,252,0.08), rgba(124,58,237,0.06)); border:1px solid rgba(125,211,252,0.18); }
            .role-btn.active::after { box-shadow: 0 6px 30px rgba(125,211,252,0.18); }
            .hint { font-size:13px; color:rgba(230,246,255,0.8); margin-bottom:8px; }
            .right { width:360px; }
            form { display:flex; flex-direction:column; gap:12px; }
            label { font-size:13px; color:rgba(200,220,240,0.9); }
            .field { position:relative; }
            input[type="text"], input[type="password"] { width:100%; padding:12px 14px; border-radius:10px; border:1px solid rgba(255,255,255,0.06); background: rgba(255,255,255,0.02); color: #e6f6ff; outline:none; transition: box-shadow 180ms ease, border-color 180ms ease, transform 180ms ease; }
            input::placeholder{ color: rgba(230,246,255,0.35); }
            input:focus { box-shadow: 0 6px 30px rgba(124,58,237,0.12); border-color: rgba(125,211,252,0.22); transform: translateY(-2px); }
            .submit { width:100%; padding:12px; border-radius:12px; background: linear-gradient(90deg,var(--accent),var(--accent-2)); color:#021124; border:0; font-weight:700; cursor:pointer; box-shadow: 0 8px 30px rgba(124,58,237,0.16); transition: transform 160ms ease, box-shadow 160ms ease; }
            .submit:hover { transform: translateY(-3px); box-shadow: 0 14px 40px rgba(124,58,237,0.22); }
            .glow { position:absolute; inset:-2px; border-radius:14px; pointer-events:none; background: linear-gradient(90deg, rgba(125,211,252,0.06), rgba(124,58,237,0.06)); filter: blur(14px); opacity:0; transition: opacity 220ms ease; }
            .submit:active + .glow, .submit:focus + .glow { opacity:1; }
            .error { color:#ffb4b4; background:rgba(255,20,60,0.04); padding:8px 10px; border-radius:8px; }
            .small { font-size:12px; color:rgba(230,246,255,0.7); margin-top:8px; text-align:center; }
            .demo-note { font-size:12px; color:rgba(230,246,255,0.6); text-align:center; margin-top:6px; }
            @media (max-width:820px) { .card{flex-direction:column;padding:18px;} .right{width:100%} }
        </style>
    </head>
    <body>
        <div class="scene">
            <div class="card" role="main">
                <div class="left">
                    <div class="brand">Transparency Dashboard</div>
                    <div class="subtitle">Secure access to the public funds transparency system</div>

                    {% if error %}
                        <div class="error">{{error}}</div>
                    {% endif %}

                    <div class="roles" role="tablist" aria-label="Select role">
                        <button type="button" id="govBtn" class="role-btn" onclick="selectRole('government','gov','gov123')">Government</button>
                        <button type="button" id="contractorBtn" class="role-btn" onclick="selectRole('contractor','contractor','contract123')">Contractor</button>
                        <button type="button" id="publicBtn" class="role-btn" onclick="selectRole('public','public','public123')">Public</button>
                    </div>

                    <div class="hint" id="roleHint">Select a role to auto-fill demo credentials.</div>
                    <div class="demo-note">Demo accounts: gov / gov123 • contractor / contract123 • public / public123</div>
                </div>

                <div class="right">
                    <form method="POST" onsubmit="return ensureRoleSelected();">
                        <input type="hidden" name="role" id="roleInput" value="{{selected_role}}">
                        <div class="field">
                            <label for="username">Username</label>
                            <input id="username" type="text" name="username" placeholder="Enter username" autocomplete="username" value="">
                        </div>

                        <div class="field">
                            <label for="password">Password</label>
                            <input id="password" type="password" name="password" placeholder="Enter password" autocomplete="current-password" value="">
                        </div>

                        <div style="position:relative">
                            <button class="submit" type="submit">Sign in</button>
                            <div class="glow"></div>
                        </div>
                    </form>
                </div>
            </div>
        </div>

        <script>
            const roleMap = {
                "government": {user: "gov", pass: "gov123", btnId: "govBtn"},
                "contractor": {user: "contractor", pass: "contract123", btnId: "contractorBtn"},
                "public": {user: "public", pass: "public123", btnId: "publicBtn"}
            };

            function clearActive() {
                Object.values(roleMap).forEach(r => document.getElementById(r.btnId).classList.remove('active'));
            }

            function selectRole(role, username, passwordHint) {
                document.getElementById('roleInput').value = role;
                document.getElementById('username').value = username;
                document.getElementById('password').value = passwordHint;
                document.getElementById('roleHint').innerText = 'Selected role: ' + role + ' — demo credentials auto-filled.';
                clearActive();
                const btn = document.getElementById(roleMap[role].btnId);
                if (btn) btn.classList.add('active');
                // subtle scale effect
                btn.animate([{ transform: 'scale(0.98)' }, { transform: 'scale(1)' }], { duration: 180, easing: 'ease-out' });
            }

            function ensureRoleSelected() {
                const role = document.getElementById('roleInput').value;
                if (!role) {
                    // friendly inline hint instead of alert
                    const hint = document.getElementById('roleHint');
                    hint.style.color = '#ffb4b4';
                    hint.innerText = 'Please select a role before logging in.';
                    setTimeout(()=>{ hint.style.color=''; hint.innerText='Select a role to auto-fill demo credentials.'; }, 2500);
                    return false;
                }
                return true;
            }

            // If server passed a selected_role, mark it active on load
            (function init() {
                const sel = "{{selected_role}}";
                if (sel && roleMap[sel]) selectRole(sel, roleMap[sel].user, roleMap[sel].pass);
            })();
        </script>
    </body>
    </html>
    """

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        selected_role = request.form.get("role", "")

        if username in users and users[username]["password"] == password and users[username]["role"] == selected_role:
            session["role"] = users[username]["role"]
            return redirect("/")
        else:
            error = "Invalid credentials or role. Make sure role matches the account."
            return render_template_string(login_html, error=error, selected_role=selected_role)

    return render_template_string(login_html, error=None, selected_role="")


@app.route("/logout")
def logout():
    session.pop("role", None)
    return redirect("/login")

# ---------------------------
# CREATE PROJECT (Government Only)
# ---------------------------
@app.route("/create_project", methods=["GET", "POST"])
def create_project():
    if session.get("role") != "government":
        return "Unauthorized"

    if request.method == "POST":
        project_id = request.form["project_id"]
        name = request.form["name"]
        budget = float(request.form["budget"])
        contractor_name = request.form["contractor"]

        project = GovernmentProject(project_id, name, budget)
        contractor = Contractor(project_id, contractor_name)

        projects[project_id] = project
        contractors[project_id] = contractor
        payment_history[project_id] = []
        work_logs[project_id] = []
        ratings[project_id] = []
 
        blockchain.add_block({
            "action": "Project Created",
            "project_id": project_id,
            "name": name,
            "budget": budget,
            "contractor": contractor_name
        })

        # notify connected clients about the new project
        try:
            socketio.emit('refresh', {'msg': f'Project {project_id} created'}, broadcast=True)
        except Exception:
            pass

        return redirect("/")

    return """
        <h2>Create New Project</h2>
        <form method="POST">
            Project ID: <input name="project_id"><br><br>
            Project Name: <input name="name"><br><br>
            Budget: <input name="budget"><br><br>
            Contractor Name: <input name="contractor"><br><br>
            <button type="submit">Create</button>
        </form>
    """

# ---------------------------
# RELEASE FUNDS
# ---------------------------
@app.route("/release/<project_id>")
def release(project_id):
    if session.get("role") != "government":
        return "Unauthorized"

    project = projects.get(project_id)
    contractor = contractors.get(project_id)

    if not project:
        return "Project not found"

    for milestone in project.milestones:
        if milestone not in project.completed_milestones:
            amount = project.release_funds(milestone)

            if isinstance(amount, (int, float)):
                contractor.receive_funds(amount)

                blockchain.add_block({
                    "action": "Milestone Completed",
                    "project_id": project_id,
                    "milestone": milestone,
                    "released_amount": amount,
                    "contractor_balance": contractor.balance
                })
                # notify clients about milestone release
                try:
                    socketio.emit('refresh', {'msg': f'Milestone {milestone} released for {project_id}'}, broadcast=True)
                except Exception:
                    pass
                # record a simple work log (days_taken placeholder or computed)
                completed_at = datetime.datetime.utcnow().isoformat()
                # simple heuristic: days_taken = 7
                days_taken = 7
                work_logs.setdefault(project_id, []).append({
                    "milestone": milestone,
                    "completed_at": completed_at,
                    "days_taken": days_taken
                })

            break
    else:
        return "All milestones already completed."

    return redirect("/")


# ---------------------------
# CONTRACTOR PAYMENT WITH AI FRAUD CHECK
# ---------------------------
@app.route("/pay/<project_id>", methods=["GET", "POST"])
def pay(project_id):
    if session.get("role") != "contractor":
        return "Unauthorized"

    contractor = contractors.get(project_id)
    project = projects.get(project_id)

    if not contractor:
        return "Invalid Project"
    if request.method == "POST":
        # Expect files: before and after images, plus recipient and amount
        recipient = request.form.get("recipient", "").strip()
        try:
            amount = float(request.form.get("amount", 0))
        except:
            return "Invalid amount"

        before_file = request.files.get("before")
        after_file = request.files.get("after")

        if not before_file or not allowed_file(before_file.filename):
            return "Invalid or missing BEFORE image."
        if not after_file or not allowed_file(after_file.filename):
            return "Invalid or missing AFTER image."

        # save files under uploads/<project_id>/
        proj_dir = os.path.join(UPLOAD_ROOT, project_id)
        os.makedirs(proj_dir, exist_ok=True)

        before_fn = secure_filename(f"pay_before_{int(__import__('time').time())}_{before_file.filename}")
        after_fn = secure_filename(f"pay_after_{int(__import__('time').time())}_{after_file.filename}")

        before_path = os.path.join(proj_dir, before_fn)
        after_path = os.path.join(proj_dir, after_fn)
        before_file.save(before_path)
        after_file.save(after_path)

        # Verify images using AI helper
        try:
            res = image_module.verify_progress(before_path, after_path)
        except Exception as e:
            return f"Image verification failed: {e}"

        if not res.get("verdict"):
            # record attempt on blockchain for audit
            blockchain.add_block({
                "action": "Payment Image Verification Failed",
                "project_id": project_id,
                "details": res
            })
            try:
                socketio.emit('refresh', {'msg': f'Payment image verification failed for {project_id}'}, broadcast=True)
            except Exception:
                pass
            return f"Payment blocked by image verification. Score={res.get('score'):.4f} (threshold={res.get('threshold')})"

        # Passed image check → continue existing fraud check + payment
        feature_data = [
            amount,
            contractor.balance,
            amount / project.total_budget if project and project.total_budget else 0
        ]

        if detect_fraud(project_id, feature_data):
            blockchain.add_block({
                "action": "⚠️ Fraud Attempt Blocked",
                "project_id": project_id,
                "attempted_amount": amount,
                "recipient": recipient
            })
            try:
                socketio.emit('refresh', {'msg': f'Fraud attempt blocked for {project_id}'}, broadcast=True)
            except Exception:
                pass
            return "🚨 Fraud Detected! Payment Blocked by AI."

        # Make payment
        payment = contractor.make_payment(recipient, amount)
        if isinstance(payment, dict):
            payment_history.setdefault(project_id, []).append(feature_data)
            blockchain.add_block({
                "action": "Contractor Payment",
                "project_id": project_id,
                "details": payment,
                "remaining_balance": contractor.balance,
                "images": {"before": before_fn, "after": after_fn}
            })
            try:
                socketio.emit('refresh', {'msg': f'Payment made for {project_id}'}, broadcast=True)
            except Exception:
                pass

        return redirect("/")

    # GET → show upload form for before/after
    return f"""
        <div style="min-height:70vh;display:flex;align-items:center;justify-content:center;padding:28px;background:linear-gradient(180deg,#071427,#031021);">
            <div style="width:100%;max-width:720px;background:linear-gradient(180deg,rgba(255,255,255,0.02),rgba(255,255,255,0.01));border-radius:14px;padding:22px;box-shadow:0 12px 40px rgba(2,6,23,0.7);color:#e6f6ff;font-family:Inter, system-ui, -apple-system, Arial;">
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;">
                    <h2 style="margin:0;font-size:18px;">Make Payment — <span style="color:#7dd3fc">{project_id}</span></h2>
                    <div style="font-size:12px;color:rgba(230,246,255,0.75)">Secure upload • AI verification</div>
                </div>

                <form method="POST" enctype="multipart/form-data" style="display:flex;flex-direction:column;gap:12px;">
                    <div style="display:flex;gap:12px;flex-wrap:wrap;">
                        <div style="flex:1;min-width:220px;">
                            <label style="font-size:13px;color:rgba(230,246,255,0.85);font-weight:700">Recipient</label><br>
                            <input name="recipient" placeholder="Recipient name or account" style="width:100%;padding:10px;border-radius:10px;border:1px solid rgba(255,255,255,0.06);background:transparent;color:#e6f6ff;">
                        </div>

                        <div style="width:160px;min-width:140px;">
                            <label style="font-size:13px;color:rgba(230,246,255,0.85);font-weight:700">Amount (₹)</label><br>
                            <input name="amount" type="number" step="0.01" placeholder="0.00" style="width:100%;padding:10px;border-radius:10px;border:1px solid rgba(255,255,255,0.06);background:transparent;color:#e6f6ff;text-align:right;">
                        </div>
                    </div>

                    <div style="display:flex;gap:12px;align-items:flex-start;flex-wrap:wrap;">
                        <div style="flex:1;min-width:260px;">
                            <label style="font-size:13px;color:rgba(230,246,255,0.85);font-weight:700">Before image (current state)</label><br>
                            <input type="file" name="before" accept="image/*" required onchange="document.getElementById('beforePreview').src=window.URL.createObjectURL(this.files[0])" style="margin-top:6px;">
                        </div>

                        <div style="flex:1;min-width:260px;">
                            <label style="font-size:13px;color:rgba(230,246,255,0.85);font-weight:700">After image (work done)</label><br>
                            <input type="file" name="after" accept="image/*" required onchange="document.getElementById('afterPreview').src=window.URL.createObjectURL(this.files[0])" style="margin-top:6px;">
                        </div>

                        <div style="width:140px;display:flex;flex-direction:column;gap:8px;align-items:center;">
                            <div style="font-size:12px;color:rgba(230,246,255,0.75)">Preview</div>
                            <img id="beforePreview" src="" alt="before" style="width:120px;height:80px;object-fit:cover;border-radius:8px;background:linear-gradient(180deg,rgba(255,255,255,0.01),rgba(255,255,255,0.005));">
                            <img id="afterPreview" src="" alt="after" style="width:120px;height:80px;object-fit:cover;border-radius:8px;background:linear-gradient(180deg,rgba(255,255,255,0.01),rgba(255,255,255,0.005));">
                        </div>
                    </div>

                    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:6px;">
                        <div style="font-size:12px;color:rgba(230,246,255,0.75)">Allowed: png, jpg, jpeg, gif</div>
                        <div>
                            <button type="submit" style="padding:12px 16px;border-radius:12px;border:0;box-shadow:0 10px 30px rgba(124,58,237,0.12);background:linear-gradient(90deg,#7dd3fc,#7c3aed);color:#021124;font-weight:800;cursor:pointer;transition:transform .16s ease;" onmouseover="this.style.transform='translateY(-3px)'" onmouseout="this.style.transform=''">Submit Payment</button>
                        </div>
                    </div>
                </form>

            </div>
        </div>
    """


# New route: contractor uploads before/after images and requests next phase funding
@app.route("/request_phase/<project_id>", methods=["GET", "POST"])
def request_phase(project_id):
    if session.get("role") != "contractor":
        return "Unauthorized"

    project = projects.get(project_id)
    if not project:
        return "Invalid Project"

    if request.method == "POST":
        before = request.files.get("before")
        after = request.files.get("after")

        if not before or not allowed_file(before.filename):
            return "Invalid or missing BEFORE image."
        if not after or not allowed_file(after.filename):
            return "Invalid or missing AFTER image."

        # save files under uploads/<project_id>/
        proj_dir = os.path.join(UPLOAD_ROOT, project_id)
        os.makedirs(proj_dir, exist_ok=True)

        before_fn = secure_filename(f"before_{int(__import__('time').time())}_{before.filename}")
        after_fn = secure_filename(f"after_{int(__import__('time').time())}_{after.filename}")

        before.save(os.path.join(proj_dir, before_fn))
        after.save(os.path.join(proj_dir, after_fn))

        funding_requests[project_id] = {
            "status": "pending",
            "before": before_fn,
            "after": after_fn,
            "requested_by": "contractor"  # demo: username or session-based id
        }

        # record request on blockchain
        blockchain.add_block({
            "action": "Funding Requested",
            "project_id": project_id,
            "requested_by": funding_requests[project_id]["requested_by"]
        })
        try:
            socketio.emit('refresh', {'msg': f'Funding requested for {project_id}'}, broadcast=True)
        except Exception:
            pass

        return redirect("/")

    # GET → show simple upload form
    return f"""
        <h2>Request Next Phase Funding — Project {project_id}</h2>
        <form method="POST" enctype="multipart/form-data">
            Before Image: <input type="file" name="before" accept="image/*" required><br><br>
            After Image: <input type="file" name="after" accept="image/*" required><br><br>
            <button type="submit">Submit Funding Request</button>
        </form>
    """

# New route: government approve/deny a funding request
@app.route("/approve_request/<project_id>", methods=["POST"])
def approve_request(project_id):
    if session.get("role") != "government":
        return "Unauthorized"

    req = funding_requests.get(project_id)
    if not req or req.get("status") != "pending":
        return "No pending request."

    decision = request.form.get("decision")
    if decision == "approve":
        # approve: release next milestone for the project
        # reuse release logic by calling release() route handler function directly
        funding_requests[project_id]["status"] = "approved"
        blockchain.add_block({
            "action": "Funding Approved",
            "project_id": project_id,
            "approved_by": "government"
        })
        try:
            socketio.emit('refresh', {'msg': f'Funding approved for {project_id}'}, broadcast=True)
        except Exception:
            pass
        # call release to actually release funds (it will add its own block)
        return release(project_id)
    else:
        funding_requests[project_id]["status"] = "denied"
        blockchain.add_block({
            "action": "Funding Denied",
            "project_id": project_id,
            "denied_by": "government"
        })
        try:
            socketio.emit('refresh', {'msg': f'Funding denied for {project_id}'}, broadcast=True)
        except Exception:
            pass
        return redirect("/")

# New route: contractor requests top-up funds
@app.route("/request_topup/<project_id>", methods=["GET", "POST"])
def request_topup(project_id):
    if "role" not in session:
        return redirect("/login")
    if session.get("role") != "contractor":
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Unauthorized — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fb7185; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⛔ Access Denied</h2>
                <p>Only contractors can request additional funds for a project.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """), 403

    project = projects.get(project_id)
    if not project:
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Project Not Found — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fbbf24; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⚠️ Project Not Found</h2>
                <p>Project with ID <strong>{{project_id}}</strong> does not exist in the system.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """, project_id=project_id), 404

    if request.method == "POST":
        try:
            amount = float(request.form.get("amount", 0))
        except:
            return "Invalid amount"

        message = request.form.get("message", "").strip()
        req_id = str(int(__import__('time').time()*1000))
        req = {
            "id": req_id,
            "amount": amount,
            "message": message,
            "status": "pending",
            "requested_by": "contractor",
            "ts": req_id
        }
        fund_requests.setdefault(project_id, []).append(req)

        blockchain.add_block({
            "action": "Topup Requested",
            "project_id": project_id,
            "amount": amount,
            "requested_by": req["requested_by"]
        })
        try:
            socketio.emit('refresh', {'msg': f'Topup requested for {project_id}'}, broadcast=True)
        except Exception:
            pass

        return redirect("/")

    contractor = contractors.get(project_id)

    topup_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Request Additional Funds — {{project_id}}</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root{ --bg-a:#071033; --bg-b:#081222; --accent-1:#60a5fa; --accent-2:#7dd3fc; --accent-3:#a78bfa; }
            *{box-sizing:border-box}
            body{margin:0;font-family:'Inter', 'Segoe UI', system-ui, -apple-system, Arial; background: linear-gradient(135deg,var(--bg-a), var(--bg-b)); color:#e6f6ff; -webkit-font-smoothing:antialiased; min-height:100vh; display:flex; flex-direction:column;}
            header{padding:24px;text-align:center;background:linear-gradient(180deg, rgba(255,255,255,0.02), transparent);backdrop-filter: blur(6px);}
            header h1{margin:0;font-size:20px;letter-spacing:0.2px}
            header p{margin:6px 0 0 0;color:rgba(230,246,255,0.78)}
            .container{padding:28px;max-width:760px;margin:0 auto;width:100%;flex:1;display:flex;flex-direction:column;justify-content:center;}
            .card{background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));border-radius:14px;padding:24px;box-shadow: 0 12px 40px rgba(2,6,23,0.7);border:1px solid rgba(255,255,255,0.04);}
            .project-summary{display:grid;grid-template-columns:repeat(auto-fit, minmax(150px, 1fr));gap:12px;margin-bottom:20px;padding:14px;background:rgba(255,255,255,0.015);border-radius:10px;border:1px solid rgba(255,255,255,0.03);}
            .summary-item{font-size:12px;color:rgba(230,246,255,0.65);}
            .summary-item strong{display:block;font-size:15px;color:#fff;margin-top:2px;}
            .field{margin-bottom:16px;}
            label{font-size:13px;color:rgba(230,246,255,0.85);font-weight:700;display:block;margin-bottom:6px;}
            input[type="number"], textarea{width:100%;padding:12px 14px;border-radius:10px;border:1px solid rgba(255,255,255,0.08);background:rgba(255,255,255,0.02);color:#e6f6ff;outline:none;font-family:inherit;font-size:14px;transition:border-color 180ms ease, box-shadow 180ms ease;}
            input[type="number"]:focus, textarea:focus{border-color:rgba(125,211,252,0.3);box-shadow:0 0 14px rgba(96,165,250,0.15);}
            .btn-row{display:flex;justify-content:space-between;align-items:center;margin-top:20px;}
            .btn{padding:12px 20px;border-radius:12px;font-weight:700;text-decoration:none;display:inline-block;border:0;cursor:pointer;font-size:14px;transition:transform 160ms ease, box-shadow 160ms ease;}
            .btn-submit{background:linear-gradient(90deg,#7dd3fc,#7c3aed);color:#021124;box-shadow:0 8px 30px rgba(124,58,237,0.16);}
            .btn-submit:hover{transform:translateY(-2px);box-shadow:0 12px 36px rgba(124,58,237,0.22);}
            .btn-back{background:transparent;border:1px solid rgba(255,255,255,0.1);color:rgba(230,246,255,0.8);}
            .btn-back:hover{background:rgba(255,255,255,0.04);color:#fff;}
            .badge{background:rgba(125,211,252,0.1);color:#7dd3fc;padding:4px 10px;border-radius:8px;font-size:13px;font-weight:700;border:1px solid rgba(125,211,252,0.2);}
            footer{text-align:center;padding:20px;font-size:12px;color:rgba(230,246,255,0.5);}
        </style>
    </head>
    <body>
        <header>
            <h1>🚀 National Public Fund Transparency System</h1>
            <p>Logged in as: <strong>contractor</strong></p>
        </header>

        <div class="container">
            <div class="card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;border-bottom:1px solid rgba(255,255,255,0.06);padding-bottom:14px;">
                    <div>
                        <h2 style="margin:0;font-size:18px;color:#fff;">💰 Request Additional Funds</h2>
                        <div style="font-size:13px;color:rgba(230,246,255,0.7);margin-top:4px;">Submit a top-up funding request for government review and approval</div>
                    </div>
                    <span class="badge">Project: {{project_id}}</span>
                </div>

                <div class="project-summary">
                    <div class="summary-item">
                        Project Name
                        <strong>{{project.project_name}}</strong>
                    </div>
                    <div class="summary-item">
                        Total Budget
                        <strong>₹{{project.total_budget}}</strong>
                    </div>
                    <div class="summary-item">
                        Released Amount
                        <strong>₹{{project.released_amount}}</strong>
                    </div>
                    <div class="summary-item">
                        Contractor
                        <strong>{{contractor.name if contractor else '—'}}</strong>
                    </div>
                </div>

                <form method="POST" action="/request_topup/{{project_id}}">
                    <div class="field">
                        <label for="amount">Top-up Amount (₹)</label>
                        <input id="amount" name="amount" type="number" step="0.01" min="1" placeholder="Enter amount (e.g. 50000)" required>
                    </div>

                    <div class="field">
                        <label for="message">Reason / Justification</label>
                        <textarea id="message" name="message" rows="3" placeholder="Explain why additional funds are needed..." required></textarea>
                    </div>

                    <div class="btn-row">
                        <a href="/" class="btn btn-back">← Back to Dashboard</a>
                        <button type="submit" class="btn btn-submit">Submit Top-up Request</button>
                    </div>
                </form>
            </div>
        </div>

        <footer>
            © 2026 Transparency Blockchain Prototype | AI Powered Fraud Detection
        </footer>
    </body>
    </html>
    """

    return render_template_string(topup_html, project=project, project_id=project_id, contractor=contractor)

# Route: government reviews, approves or denies top-up
@app.route("/handle_topup/<project_id>/<req_id>", methods=["GET", "POST"])
def handle_topup(project_id, req_id):
    if "role" not in session:
        return redirect("/login")
    if session.get("role") != "government":
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Unauthorized — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fb7185; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⛔ Access Denied</h2>
                <p>Only government officials can review and handle top-up requests.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """), 403

    project = projects.get(project_id)
    if not project:
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Project Not Found — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fbbf24; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⚠️ Project Not Found</h2>
                <p>Project with ID <strong>{{project_id}}</strong> does not exist in the system.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """, project_id=project_id), 404

    lst = fund_requests.get(project_id, [])
    req = next((r for r in lst if r["id"] == req_id), None)
    if not req:
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Request Not Found — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fbbf24; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⚠️ Request Not Found</h2>
                <p>Top-up request with ID <strong>{{req_id}}</strong> for project <strong>{{project_id}}</strong> does not exist or has expired.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """, project_id=project_id, req_id=req_id), 404

    if request.method == "POST":
        if req["status"] != "pending":
            return redirect("/")
        decision = request.form.get("decision")
        if decision == "approve":
            req["status"] = "approved"
            blockchain.add_block({
                "action": "Topup Approved",
                "project_id": project_id,
                "amount": req["amount"],
                "approved_by": "government"
            })
            try:
                socketio.emit('refresh', {'msg': f'Topup approved for {project_id}'}, broadcast=True)
            except Exception:
                pass
            # release next milestone (same behavior as release route)
            return release(project_id)
        else:
            req["status"] = "denied"
            blockchain.add_block({
                "action": "Topup Denied",
                "project_id": project_id,
                "denied_by": "government"
            })
            try:
                socketio.emit('refresh', {'msg': f'Topup denied for {project_id}'}, broadcast=True)
            except Exception:
                pass
            return redirect("/")

    contractor = contractors.get(project_id)

    handle_topup_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Review Top-Up Request — {{project_id}}</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root{ --bg-a:#071033; --bg-b:#081222; --accent-1:#60a5fa; --accent-2:#7dd3fc; --accent-3:#a78bfa; }
            *{box-sizing:border-box}
            body{margin:0;font-family:'Inter', 'Segoe UI', system-ui, -apple-system, Arial; background: linear-gradient(135deg,var(--bg-a), var(--bg-b)); color:#e6f6ff; -webkit-font-smoothing:antialiased; min-height:100vh; display:flex; flex-direction:column;}
            header{padding:24px;text-align:center;background:linear-gradient(180deg, rgba(255,255,255,0.02), transparent);backdrop-filter: blur(6px);}
            header h1{margin:0;font-size:20px;letter-spacing:0.2px}
            header p{margin:6px 0 0 0;color:rgba(230,246,255,0.78)}
            .container{padding:28px;max-width:760px;margin:0 auto;width:100%;flex:1;display:flex;flex-direction:column;justify-content:center;}
            .card{background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));border-radius:14px;padding:24px;box-shadow: 0 12px 40px rgba(2,6,23,0.7);border:1px solid rgba(255,255,255,0.04);}
            .project-summary{display:grid;grid-template-columns:repeat(auto-fit, minmax(150px, 1fr));gap:12px;margin-bottom:20px;padding:14px;background:rgba(255,255,255,0.015);border-radius:10px;border:1px solid rgba(255,255,255,0.03);}
            .summary-item{font-size:12px;color:rgba(230,246,255,0.65);}
            .summary-item strong{display:block;font-size:15px;color:#fff;margin-top:2px;}
            .request-box{background:rgba(255,255,255,0.02);border-radius:12px;padding:18px;margin-bottom:20px;border:1px solid rgba(255,255,255,0.05);}
            .req-row{display:flex;justify-content:space-between;align-items:flex-start;padding:8px 0;border-bottom:1px dashed rgba(255,255,255,0.04);font-size:13px;}
            .req-row:last-child{border-bottom:0;}
            .req-label{color:rgba(230,246,255,0.7);font-weight:600;}
            .req-value{color:#fff;font-weight:700;text-align:right;max-width:65%;word-break:break-word;}
            .badge{background:rgba(125,211,252,0.1);color:#7dd3fc;padding:4px 10px;border-radius:8px;font-size:13px;font-weight:700;border:1px solid rgba(125,211,252,0.2);}
            .badge-pending{background:#fef3c7;color:#071133;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;}
            .badge-approved{background:#bbf7d0;color:#071133;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;}
            .badge-denied{background:#fecdd3;color:#071133;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;}
            .btn-row{display:flex;justify-content:space-between;align-items:center;margin-top:20px;gap:12px;flex-wrap:wrap;}
            .btn-actions{display:flex;gap:10px;}
            .btn{padding:12px 20px;border-radius:12px;font-weight:700;text-decoration:none;display:inline-block;border:0;cursor:pointer;font-size:14px;transition:transform 160ms ease, box-shadow 160ms ease;}
            .btn-approve{background:linear-gradient(90deg,#34d399,#60a5fa);color:#021124;box-shadow:0 8px 24px rgba(52,211,153,0.2);}
            .btn-approve:hover{transform:translateY(-2px);box-shadow:0 12px 30px rgba(52,211,153,0.3);}
            .btn-deny{background:linear-gradient(90deg,#fb7185,#ef4444);color:#fff;box-shadow:0 8px 24px rgba(239,68,68,0.2);}
            .btn-deny:hover{transform:translateY(-2px);box-shadow:0 12px 30px rgba(239,68,68,0.3);}
            .btn-back{background:transparent;border:1px solid rgba(255,255,255,0.1);color:rgba(230,246,255,0.8);}
            .btn-back:hover{background:rgba(255,255,255,0.04);color:#fff;}
            .status-banner{padding:14px;border-radius:10px;text-align:center;font-weight:600;font-size:14px;margin-top:14px;}
            .status-banner.approved{background:rgba(52,211,153,0.12);border:1px solid rgba(52,211,153,0.3);color:#6ee7b7;}
            .status-banner.denied{background:rgba(239,68,68,0.12);border:1px solid rgba(239,68,68,0.3);color:#fca5a5;}
            footer{text-align:center;padding:20px;font-size:12px;color:rgba(230,246,255,0.5);}
        </style>
    </head>
    <body>
        <header>
            <h1>🚀 National Public Fund Transparency System</h1>
            <p>Logged in as: <strong>government</strong></p>
        </header>

        <div class="container">
            <div class="card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;border-bottom:1px solid rgba(255,255,255,0.06);padding-bottom:14px;flex-wrap:wrap;gap:8px;">
                    <div>
                        <h2 style="margin:0;font-size:18px;color:#fff;">⚖️ Review Top-Up Request</h2>
                        <div style="font-size:13px;color:rgba(230,246,255,0.7);margin-top:4px;">Government review and decision on contractor additional funding request</div>
                    </div>
                    <div style="display:flex;gap:8px;">
                        <span class="badge">Project: {{project_id}}</span>
                        <span class="badge">Req: #{{req_id}}</span>
                    </div>
                </div>

                <div class="project-summary">
                    <div class="summary-item">
                        Project Name
                        <strong>{{project.project_name}}</strong>
                    </div>
                    <div class="summary-item">
                        Total Budget
                        <strong>₹{{project.total_budget}}</strong>
                    </div>
                    <div class="summary-item">
                        Released Amount
                        <strong>₹{{project.released_amount|round(2)}}</strong>
                    </div>
                    <div class="summary-item">
                        Contractor
                        <strong>{{contractor.name if contractor else '—'}}</strong>
                    </div>
                </div>

                <div class="request-box">
                    <div class="req-row">
                        <span class="req-label">Requested Top-Up Amount:</span>
                        <span class="req-value" style="font-size:16px;color:#7dd3fc;">₹{{req.amount}}</span>
                    </div>
                    <div class="req-row">
                        <span class="req-label">Requested By:</span>
                        <span class="req-value">{{req.requested_by}}</span>
                    </div>
                    <div class="req-row">
                        <span class="req-label">Current Status:</span>
                        <span class="req-value">
                            {% if req.status == 'pending' %}
                                <span class="badge-pending">PENDING</span>
                            {% elif req.status == 'approved' %}
                                <span class="badge-approved">APPROVED</span>
                            {% elif req.status == 'denied' %}
                                <span class="badge-denied">DENIED</span>
                            {% else %}
                                <span class="badge">{{req.status}}</span>
                            {% endif %}
                        </span>
                    </div>
                    <div class="req-row">
                        <span class="req-label">Justification / Reason:</span>
                        <span class="req-value" style="font-weight:400;color:rgba(230,246,255,0.9);text-align:left;">{{req.message}}</span>
                    </div>
                </div>

                {% if req.status == 'pending' %}
                    <form method="POST" action="/handle_topup/{{project_id}}/{{req_id}}">
                        <div class="btn-row">
                            <a href="/" class="btn btn-back">← Back to Dashboard</a>
                            <div class="btn-actions">
                                <button type="submit" name="decision" value="deny" class="btn btn-deny">✕ Deny Request</button>
                                <button type="submit" name="decision" value="approve" class="btn btn-approve">✓ Approve & Release Next Milestone</button>
                            </div>
                        </div>
                    </form>
                {% else %}
                    <div class="status-banner {{req.status}}">
                        This top-up request has already been <strong>{{req.status|upper}}</strong> by the government.
                    </div>
                    <div class="btn-row" style="justify-content:center;margin-top:16px;">
                        <a href="/" class="btn btn-back">← Back to Dashboard</a>
                    </div>
                {% endif %}
            </div>
        </div>

        <footer>
            © 2026 Transparency Blockchain Prototype | AI Powered Fraud Detection
        </footer>
    </body>
    </html>
    """

    return render_template_string(handle_topup_html, project=project, project_id=project_id, req=req, req_id=req_id, contractor=contractor)

# ---------------------------
# QUOTATION ROUTES (Contractor submits, Government reviews & compares)
# ---------------------------
@app.route("/quotation/<project_id>", methods=["GET", "POST"])
def quotation(project_id):
    if "role" not in session:
        return redirect("/login")
    if session.get("role") != "contractor":
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Unauthorized — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fb7185; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⛔ Access Denied</h2>
                <p>Only contractors can submit quotations for a project.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """), 403

    project = projects.get(project_id)
    if not project:
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Project Not Found — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fbbf24; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⚠️ Project Not Found</h2>
                <p>Project with ID <strong>{{project_id}}</strong> does not exist in the system.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """, project_id=project_id), 404

    contractor = contractors.get(project_id)
    error_msg = None

    if request.method == "POST":
        company_name = request.form.get("company_name", "").strip()
        validity_period = request.form.get("validity_period", "").strip()
        terms = request.form.get("terms", "").strip()
        descriptions = request.form.getlist("description[]")
        quantities = request.form.getlist("quantity[]")
        unit_prices = request.form.getlist("unit_price[]")

        try:
            gst_percent = float(request.form.get("gst_percent", 0) or 0)
            other_charges = float(request.form.get("other_charges", 0) or 0)
            if gst_percent < 0 or other_charges < 0:
                raise ValueError("Negative values not allowed")
        except Exception:
            error_msg = "Invalid GST percentage or other charges."

        items = []
        subtotal = 0.0
        if not error_msg:
            for desc, qty_raw, price_raw in zip(descriptions, quantities, unit_prices):
                desc = desc.strip()
                if not desc and not qty_raw.strip() and not price_raw.strip():
                    continue
                try:
                    qty = float(qty_raw)
                    unit_price = float(price_raw)
                    if not desc or qty <= 0 or unit_price < 0:
                        raise ValueError("Invalid line item")
                except Exception:
                    error_msg = "Please enter valid description, quantity (> 0), and unit price (>= 0) for all items."
                    break
                line_total = round(qty * unit_price, 2)
                subtotal = round(subtotal + line_total, 2)
                items.append({
                    "description": desc,
                    "qty": qty,
                    "unit_price": round(unit_price, 2),
                    "line_total": line_total
                })

        if not error_msg and not company_name:
            error_msg = "Contractor / company name is required."
        if not error_msg and not items:
            error_msg = "Please add at least one work/material item."
        if not error_msg and not validity_period:
            error_msg = "Validity period is required."

        if not error_msg:
            gst_amount = round(subtotal * (gst_percent / 100.0), 2)
            total_cost = round(subtotal + gst_amount + other_charges, 2)
            quote_id = str(int(__import__('time').time() * 1000))
            quote = {
                "id": quote_id,
                "company_name": company_name,
                "items": items,
                "subtotal": subtotal,
                "gst_percent": round(gst_percent, 2),
                "gst_amount": gst_amount,
                "other_charges": round(other_charges, 2),
                "total_cost": total_cost,
                "validity_period": validity_period,
                "terms": terms or "Standard government procurement terms apply.",
                "status": "pending",
                "submitted_by": "contractor",
                "ts": datetime.datetime.utcnow().isoformat()
            }
            quotations.setdefault(project_id, []).append(quote)

            blockchain.add_block({
                "action": "Quotation Submitted",
                "project_id": project_id,
                "quote_id": quote_id,
                "company_name": company_name,
                "items_count": len(items),
                "subtotal": subtotal,
                "gst_amount": gst_amount,
                "other_charges": round(other_charges, 2),
                "total_cost": total_cost,
                "validity_period": validity_period
            })
            try:
                socketio.emit('refresh', {'msg': f'Quotation submitted for {project_id} by {company_name}'}, broadcast=True)
            except Exception:
                pass

            return redirect(f"/quotation/{project_id}")

    project_quotes = quotations.get(project_id, [])

    quotation_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Submit Quotation — {{project_id}}</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root{ --bg-a:#071033; --bg-b:#081222; --accent-1:#60a5fa; --accent-2:#7dd3fc; --accent-3:#a78bfa; }
            *{box-sizing:border-box}
            body{margin:0;font-family:'Inter', 'Segoe UI', system-ui, -apple-system, Arial; background: linear-gradient(135deg,var(--bg-a), var(--bg-b)); color:#e6f6ff; -webkit-font-smoothing:antialiased; min-height:100vh; display:flex; flex-direction:column;}
            header{padding:24px;text-align:center;background:linear-gradient(180deg, rgba(255,255,255,0.02), transparent);backdrop-filter: blur(6px);}
            header h1{margin:0;font-size:20px;letter-spacing:0.2px}
            header p{margin:6px 0 0 0;color:rgba(230,246,255,0.78)}
            .container{padding:24px;max-width:960px;margin:0 auto;width:100%;flex:1;}
            .card{background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));border-radius:14px;padding:24px;margin-bottom:20px;box-shadow: 0 12px 40px rgba(2,6,23,0.7);border:1px solid rgba(255,255,255,0.05);}
            .project-summary{display:grid;grid-template-columns:repeat(auto-fit, minmax(150px, 1fr));gap:12px;margin-bottom:20px;padding:14px;background:rgba(255,255,255,0.015);border-radius:10px;border:1px solid rgba(255,255,255,0.04);}
            .summary-item{font-size:12px;color:rgba(230,246,255,0.65);}
            .summary-item strong{display:block;font-size:15px;color:#fff;margin-top:2px;}
            .field{margin-bottom:14px;}
            .grid-2{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;}
            label{font-size:13px;color:rgba(230,246,255,0.85);font-weight:700;display:block;margin-bottom:6px;}
            input[type="text"], input[type="number"], textarea{width:100%;padding:10px 12px;border-radius:10px;border:1px solid rgba(255,255,255,0.09);background:rgba(255,255,255,0.02);color:#e6f6ff;outline:none;font-family:inherit;font-size:14px;}
            input:focus, textarea:focus{border-color:rgba(125,211,252,0.4);box-shadow:0 0 12px rgba(96,165,250,0.16);}
            .items-table{width:100%;border-collapse:collapse;margin-top:8px;}
            .items-table th{font-size:12px;text-align:left;color:rgba(230,246,255,0.7);padding:8px 6px;border-bottom:1px solid rgba(255,255,255,0.08);}
            .items-table td{padding:6px;vertical-align:middle;}
            .line-total{font-weight:700;color:#7dd3fc;font-size:13px;white-space:nowrap;}
            .totals-box{background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.06);border-radius:12px;padding:14px;margin-top:14px;max-width:360px;margin-left:auto;}
            .total-row{display:flex;justify-content:space-between;padding:5px 0;font-size:13px;color:rgba(230,246,255,0.82);}
            .total-row.grand{border-top:1px solid rgba(255,255,255,0.1);margin-top:6px;padding-top:10px;font-size:16px;font-weight:800;color:#fbbf24;}
            .btn-row{display:flex;justify-content:space-between;align-items:center;margin-top:20px;gap:12px;flex-wrap:wrap;}
            .btn{padding:11px 18px;border-radius:12px;font-weight:700;text-decoration:none;display:inline-block;border:0;cursor:pointer;font-size:14px;transition:transform 160ms ease, box-shadow 160ms ease;}
            .btn-submit{background:linear-gradient(90deg,#fbbf24,#f59e0b);color:#021124;box-shadow:0 8px 26px rgba(245,158,11,0.2);}
            .btn-submit:hover{transform:translateY(-2px);box-shadow:0 12px 32px rgba(245,158,11,0.28);}
            .btn-add{background:rgba(125,211,252,0.12);color:#7dd3fc;border:1px solid rgba(125,211,252,0.25);padding:8px 14px;font-size:13px;margin-top:8px;}
            .btn-remove{background:rgba(239,68,68,0.15);color:#fca5a5;border:1px solid rgba(239,68,68,0.25);padding:6px 10px;border-radius:8px;cursor:pointer;font-weight:700;}
            .btn-back{background:transparent;border:1px solid rgba(255,255,255,0.12);color:rgba(230,246,255,0.85);}
            .badge{background:rgba(251,191,36,0.12);color:#fbbf24;padding:4px 10px;border-radius:8px;font-size:13px;font-weight:700;border:1px solid rgba(251,191,36,0.25);}
            .badge-pending{background:#fef3c7;color:#071133;padding:3px 9px;border-radius:8px;font-size:11px;font-weight:700;}
            .badge-approved{background:#bbf7d0;color:#071133;padding:3px 9px;border-radius:8px;font-size:11px;font-weight:700;}
            .badge-denied{background:#fecdd3;color:#071133;padding:3px 9px;border-radius:8px;font-size:11px;font-weight:700;}
            .error-box{background:rgba(239,68,68,0.14);border:1px solid rgba(239,68,68,0.35);color:#fecaca;padding:10px 14px;border-radius:10px;margin-bottom:16px;font-size:13px;}
            .quote-card{background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.06);border-radius:12px;padding:14px;margin-top:12px;}
            .quote-head{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;}
            footer{text-align:center;padding:20px;font-size:12px;color:rgba(230,246,255,0.5);}
        </style>
    </head>
    <body>
        <header>
            <h1>🚀 National Public Fund Transparency System</h1>
            <p>Logged in as: <strong>contractor</strong></p>
        </header>

        <div class="container">
            <div class="card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;border-bottom:1px solid rgba(255,255,255,0.06);padding-bottom:14px;flex-wrap:wrap;gap:8px;">
                    <div>
                        <h2 style="margin:0;font-size:18px;color:#fff;">📄 Submit Formal Quotation</h2>
                        <div style="font-size:13px;color:rgba(230,246,255,0.7);margin-top:4px;">Provide estimated cost of work &amp; materials before work begins (not a payment invoice)</div>
                    </div>
                    <span class="badge">Project: {{project_id}}</span>
                </div>

                <div class="project-summary">
                    <div class="summary-item">Project Name<strong>{{project.project_name}}</strong></div>
                    <div class="summary-item">Allocated Budget<strong>₹{{project.total_budget}}</strong></div>
                    <div class="summary-item">Released Amount<strong>₹{{project.released_amount|round(2)}}</strong></div>
                    <div class="summary-item">Assigned Contractor<strong>{{contractor.name if contractor else '—'}}</strong></div>
                </div>

                {% if error_msg %}
                    <div class="error-box">⚠️ {{error_msg}}</div>
                {% endif %}

                <form method="POST" action="/quotation/{{project_id}}" id="quotationForm">
                    <div class="grid-2">
                        <div class="field">
                            <label for="company_name">Contractor / Company Name</label>
                            <input id="company_name" name="company_name" type="text" value="{{contractor.name if contractor else ''}}" placeholder="e.g. Acme Infra Pvt Ltd" required>
                        </div>
                        <div class="field">
                            <label for="validity_period">Validity Period</label>
                            <input id="validity_period" name="validity_period" type="text" value="30 Days" placeholder="e.g. 30 Days or Valid till 31 Jan 2027" required>
                        </div>
                    </div>

                    <div class="field">
                        <label>Work / Material Cost Breakdown</label>
                        <div style="overflow-x:auto;">
                            <table class="items-table" id="itemsTable">
                                <thead>
                                    <tr>
                                        <th style="width:45%;">Description of Work / Material</th>
                                        <th style="width:15%;">Quantity</th>
                                        <th style="width:18%;">Unit Price (₹)</th>
                                        <th style="width:15%;">Line Total</th>
                                        <th style="width:7%;"></th>
                                    </tr>
                                </thead>
                                <tbody id="itemsBody">
                                    <tr class="item-row">
                                        <td><input name="description[]" type="text" placeholder="e.g. Cement / Road Laying / Labor" required></td>
                                        <td><input name="quantity[]" type="number" step="0.01" min="0.01" value="1" oninput="recalc()" required></td>
                                        <td><input name="unit_price[]" type="number" step="0.01" min="0" placeholder="0.00" oninput="recalc()" required></td>
                                        <td class="line-total">₹0.00</td>
                                        <td><button type="button" class="btn-remove" onclick="removeRow(this)">✕</button></td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>
                        <button type="button" class="btn btn-add" onclick="addRow()">+ Add Another Item</button>
                    </div>

                    <div class="grid-2" style="margin-top:16px;">
                        <div class="field">
                            <label for="gst_percent">GST (%)</label>
                            <input id="gst_percent" name="gst_percent" type="number" step="0.01" min="0" value="18" oninput="recalc()">
                        </div>
                        <div class="field">
                            <label for="other_charges">Other Charges (₹) <span style="font-weight:400;color:rgba(230,246,255,0.55);">(transport, setup, etc.)</span></label>
                            <input id="other_charges" name="other_charges" type="number" step="0.01" min="0" value="0" oninput="recalc()">
                        </div>
                    </div>

                    <div class="totals-box">
                        <div class="total-row"><span>Subtotal:</span><strong id="subTotalText">₹0.00</strong></div>
                        <div class="total-row"><span>GST (<span id="gstPctText">18</span>%):</span><strong id="gstAmtText">₹0.00</strong></div>
                        <div class="total-row"><span>Other Charges:</span><strong id="otherAmtText">₹0.00</strong></div>
                        <div class="total-row grand"><span>Total Estimated Cost:</span><span id="grandTotalText">₹0.00</span></div>
                    </div>

                    <div class="field" style="margin-top:16px;">
                        <label for="terms">Terms &amp; Conditions</label>
                        <textarea id="terms" name="terms" rows="3" placeholder="Delivery timeline, warranty, material quality standards, payment terms...">Prices are estimates valid for the stated period. Work commences upon official government approval. Subject to quality inspection and milestone verification.</textarea>
                    </div>

                    <div class="btn-row">
                        <a href="/" class="btn btn-back">← Back to Dashboard</a>
                        <button type="submit" class="btn btn-submit">Submit Quotation</button>
                    </div>
                </form>
            </div>

            <div class="card">
                <h3 style="margin-top:0;font-size:16px;color:#fff;">📋 Submitted Quotations for Project {{project_id}}</h3>
                {% if project_quotes|length == 0 %}
                    <p style="color:rgba(230,246,255,0.65);font-size:13px;margin-bottom:0;">No quotations submitted yet for this project.</p>
                {% else %}
                    {% for q in project_quotes|reverse %}
                        <div class="quote-card">
                            <div class="quote-head">
                                <div>
                                    <strong style="color:#fff;font-size:14px;">{{q.company_name}}</strong>
                                    <span style="color:rgba(230,246,255,0.6);font-size:12px;"> &nbsp;•&nbsp; Quote #{{q.id}} &nbsp;•&nbsp; Valid: {{q.validity_period}}</span>
                                </div>
                                <div>
                                    {% if q.status == 'pending' %}
                                        <span class="badge-pending">PENDING</span>
                                    {% elif q.status == 'approved' %}
                                        <span class="badge-approved">APPROVED</span>
                                    {% else %}
                                        <span class="badge-denied">DENIED</span>
                                    {% endif %}
                                </div>
                            </div>
                            <div style="font-size:13px;color:rgba(230,246,255,0.85);">
                                Items: <strong>{{q['items']|length}}</strong> &nbsp;|&nbsp;
                                Subtotal: <strong>₹{{q.subtotal}}</strong> &nbsp;|&nbsp;
                                GST ({{q.gst_percent}}%): <strong>₹{{q.gst_amount}}</strong> &nbsp;|&nbsp;
                                Other: <strong>₹{{q.other_charges}}</strong> &nbsp;|&nbsp;
                                <span style="color:#fbbf24;">Total Estimate: <strong>₹{{q.total_cost}}</strong></span>
                            </div>
                        </div>
                    {% endfor %}
                {% endif %}
            </div>
        </div>

        <footer>
            © 2026 Transparency Blockchain Prototype | AI Powered Fraud Detection
        </footer>

        <script>
            function addRow(){
                const tbody = document.getElementById('itemsBody');
                const tr = document.createElement('tr');
                tr.className = 'item-row';
                tr.innerHTML = '<td><input name="description[]" type="text" placeholder="Work or material description" required></td>'
                    + '<td><input name="quantity[]" type="number" step="0.01" min="0.01" value="1" oninput="recalc()" required></td>'
                    + '<td><input name="unit_price[]" type="number" step="0.01" min="0" placeholder="0.00" oninput="recalc()" required></td>'
                    + '<td class="line-total">₹0.00</td>'
                    + '<td><button type="button" class="btn-remove" onclick="removeRow(this)">✕</button></td>';
                tbody.appendChild(tr);
            }
            function removeRow(btn){
                const rows = document.querySelectorAll('#itemsBody .item-row');
                if(rows.length <= 1){ return; }
                btn.closest('tr').remove();
                recalc();
            }
            function recalc(){
                let subtotal = 0;
                document.querySelectorAll('#itemsBody .item-row').forEach(row => {
                    const qty = parseFloat(row.querySelector('input[name="quantity[]"]').value) || 0;
                    const price = parseFloat(row.querySelector('input[name="unit_price[]"]').value) || 0;
                    const lt = qty * price;
                    subtotal += lt;
                    row.querySelector('.line-total').textContent = '₹' + lt.toFixed(2);
                });
                const gstPct = parseFloat(document.getElementById('gst_percent').value) || 0;
                const other = parseFloat(document.getElementById('other_charges').value) || 0;
                const gstAmt = subtotal * (gstPct / 100);
                const grand = subtotal + gstAmt + other;
                document.getElementById('subTotalText').textContent = '₹' + subtotal.toFixed(2);
                document.getElementById('gstPctText').textContent = gstPct.toFixed(2).replace(/\\.00$/, '');
                document.getElementById('gstAmtText').textContent = '₹' + gstAmt.toFixed(2);
                document.getElementById('otherAmtText').textContent = '₹' + other.toFixed(2);
                document.getElementById('grandTotalText').textContent = '₹' + grand.toFixed(2);
            }
            document.addEventListener('DOMContentLoaded', recalc);
        </script>
    </body>
    </html>
    """
    return render_template_string(quotation_html, project=project, project_id=project_id, contractor=contractor, project_quotes=project_quotes, error_msg=error_msg)


@app.route("/handle_quotation/<project_id>/<quote_id>", methods=["GET", "POST"])
def handle_quotation(project_id, quote_id):
    if "role" not in session:
        return redirect("/login")
    if session.get("role") != "government":
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Unauthorized — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fb7185; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⛔ Access Denied</h2>
                <p>Only government officials can review and approve quotations.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """), 403

    project = projects.get(project_id)
    if not project:
        return "Project not found", 404

    lst = quotations.get(project_id, [])
    quote = next((q for q in lst if q["id"] == quote_id), None)
    if not quote:
        return render_template_string("""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Quotation Not Found — GovChain</title>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
                body { margin:0; font-family:'Inter', system-ui, -apple-system, sans-serif; background:linear-gradient(135deg,#071033,#081222); color:#e6f6ff; display:flex; align-items:center; justify-content:center; height:100vh; }
                .card { background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); border-radius:14px; padding:28px; box-shadow:0 12px 40px rgba(2,6,23,0.7); text-align:center; max-width:440px; border:1px solid rgba(255,255,255,0.05); }
                h2 { color:#fbbf24; margin-top:0; font-size:20px; }
                p { color:rgba(230,246,255,0.75); margin:12px 0 20px 0; }
                a { color:#60a5fa; text-decoration:none; font-weight:700; }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>⚠️ Quotation Not Found</h2>
                <p>Quotation <strong>#{{quote_id}}</strong> for project <strong>{{project_id}}</strong> does not exist.</p>
                <a href="/">← Back to Dashboard</a>
            </div>
        </body>
        </html>
        """, project_id=project_id, quote_id=quote_id), 404

    if request.method == "POST":
        if quote["status"] != "pending":
            return redirect("/")
        decision = request.form.get("decision")
        if decision == "approve":
            quote["status"] = "approved"
            blockchain.add_block({
                "action": "Quotation Approved",
                "project_id": project_id,
                "quote_id": quote_id,
                "company_name": quote["company_name"],
                "total_cost": quote["total_cost"],
                "approved_by": "government"
            })
            try:
                socketio.emit('refresh', {'msg': f'Quotation approved for {project_id}'}, broadcast=True)
            except Exception:
                pass
        else:
            quote["status"] = "denied"
            blockchain.add_block({
                "action": "Quotation Denied",
                "project_id": project_id,
                "quote_id": quote_id,
                "company_name": quote["company_name"],
                "denied_by": "government"
            })
            try:
                socketio.emit('refresh', {'msg': f'Quotation denied for {project_id}'}, broadcast=True)
            except Exception:
                pass
        return redirect("/")

    handle_quote_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Review Quotation — {{project_id}}</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root{ --bg-a:#071033; --bg-b:#081222; }
            *{box-sizing:border-box}
            body{margin:0;font-family:'Inter', 'Segoe UI', system-ui, -apple-system, Arial; background: linear-gradient(135deg,var(--bg-a), var(--bg-b)); color:#e6f6ff; min-height:100vh; display:flex; flex-direction:column;}
            header{padding:24px;text-align:center;background:linear-gradient(180deg, rgba(255,255,255,0.02), transparent);}
            header h1{margin:0;font-size:20px}
            .container{padding:24px;max-width:860px;margin:0 auto;width:100%;flex:1;}
            .card{background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));border-radius:14px;padding:24px;box-shadow:0 12px 40px rgba(2,6,23,0.7);border:1px solid rgba(255,255,255,0.05);}
            .summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:18px;padding:14px;background:rgba(255,255,255,0.015);border-radius:10px;border:1px solid rgba(255,255,255,0.04);}
            .summary div{font-size:12px;color:rgba(230,246,255,0.65);}
            .summary strong{display:block;font-size:14px;color:#fff;margin-top:2px;}
            table{width:100%;border-collapse:collapse;margin-top:12px;}
            th, td{padding:10px 8px;border-bottom:1px solid rgba(255,255,255,0.07);font-size:13px;text-align:left;}
            th{color:rgba(230,246,255,0.7);font-size:12px;}
            td.num, th.num{text-align:right;}
            .totals{max-width:340px;margin-left:auto;margin-top:14px;padding:12px;background:rgba(255,255,255,0.02);border-radius:10px;border:1px solid rgba(255,255,255,0.05);}
            .trow{display:flex;justify-content:space-between;padding:5px 0;font-size:13px;}
            .trow.grand{border-top:1px solid rgba(255,255,255,0.12);margin-top:6px;padding-top:8px;font-size:16px;font-weight:800;color:#fbbf24;}
            .terms{margin-top:16px;padding:12px;background:rgba(255,255,255,0.015);border-radius:10px;font-size:13px;color:rgba(230,246,255,0.85);}
            .badge{background:rgba(125,211,252,0.1);color:#7dd3fc;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;border:1px solid rgba(125,211,252,0.2);}
            .badge-pending{background:#fef3c7;color:#071133;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;}
            .badge-approved{background:#bbf7d0;color:#071133;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;}
            .badge-denied{background:#fecdd3;color:#071133;padding:4px 10px;border-radius:8px;font-size:12px;font-weight:700;}
            .btn-row{display:flex;justify-content:space-between;align-items:center;margin-top:20px;gap:10px;flex-wrap:wrap;}
            .btn{padding:11px 18px;border-radius:12px;font-weight:700;text-decoration:none;border:0;cursor:pointer;font-size:14px;}
            .btn-approve{background:linear-gradient(90deg,#34d399,#60a5fa);color:#021124;}
            .btn-deny{background:linear-gradient(90deg,#fb7185,#ef4444);color:#fff;}
            .btn-print{background:rgba(255,255,255,0.08);color:#fff;}
            .btn-back{background:transparent;border:1px solid rgba(255,255,255,0.12);color:rgba(230,246,255,0.85);}
            .status-banner{padding:12px;border-radius:10px;text-align:center;font-weight:700;margin-top:16px;}
            .status-banner.approved{background:rgba(52,211,153,0.12);border:1px solid rgba(52,211,153,0.3);color:#6ee7b7;}
            .status-banner.denied{background:rgba(239,68,68,0.12);border:1px solid rgba(239,68,68,0.3);color:#fca5a5;}
            @media print { body{background:#fff;color:#000;} .btn-row, header p{display:none;} .card{box-shadow:none;border:1px solid #ccc;background:#fff;color:#000;} .summary strong, td, th, .terms{color:#000;} }
        </style>
    </head>
    <body>
        <header>
            <h1>🚀 National Public Fund Transparency System</h1>
            <p>Logged in as: <strong>government</strong></p>
        </header>
        <div class="container">
            <div class="card">
                <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid rgba(255,255,255,0.06);padding-bottom:12px;margin-bottom:16px;flex-wrap:wrap;gap:8px;">
                    <div>
                        <h2 style="margin:0;font-size:18px;">📄 Formal Quotation Document</h2>
                        <div style="font-size:12px;color:rgba(230,246,255,0.65);margin-top:4px;">Estimated cost document submitted before starting work (not an invoice)</div>
                    </div>
                    <div style="display:flex;gap:8px;align-items:center;">
                        <span class="badge">Quote #{{quote.id}}</span>
                        {% if quote.status == 'pending' %}
                            <span class="badge-pending">PENDING</span>
                        {% elif quote.status == 'approved' %}
                            <span class="badge-approved">APPROVED</span>
                        {% else %}
                            <span class="badge-denied">DENIED</span>
                        {% endif %}
                    </div>
                </div>

                <div class="summary">
                    <div>Project<strong>{{project.project_name}} ({{project_id}})</strong></div>
                    <div>Company Name<strong>{{quote.company_name}}</strong></div>
                    <div>Validity Period<strong>{{quote.validity_period}}</strong></div>
                    <div>Project Budget<strong>₹{{project.total_budget}}</strong></div>
                </div>

                <table>
                    <thead>
                        <tr>
                            <th>Description of Work / Material</th>
                            <th class="num">Qty</th>
                            <th class="num">Unit Price (₹)</th>
                            <th class="num">Line Total (₹)</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for item in quote['items'] %}
                            <tr>
                                <td>{{item.description}}</td>
                                <td class="num">{{item.qty}}</td>
                                <td class="num">₹{{item.unit_price}}</td>
                                <td class="num">₹{{item.line_total}}</td>
                            </tr>
                        {% endfor %}
                    </tbody>
                </table>

                <div class="totals">
                    <div class="trow"><span>Subtotal:</span><strong>₹{{quote.subtotal}}</strong></div>
                    <div class="trow"><span>GST ({{quote.gst_percent}}%):</span><strong>₹{{quote.gst_amount}}</strong></div>
                    <div class="trow"><span>Other Charges:</span><strong>₹{{quote.other_charges}}</strong></div>
                    <div class="trow grand"><span>Total Estimated Cost:</span><span>₹{{quote.total_cost}}</span></div>
                </div>

                <div class="terms">
                    <strong>Terms &amp; Conditions:</strong><br>{{quote.terms}}
                </div>

                {% if quote.status == 'pending' %}
                    <form method="POST" action="/handle_quotation/{{project_id}}/{{quote.id}}">
                        <div class="btn-row">
                            <div style="display:flex;gap:8px;">
                                <a href="/" class="btn btn-back">← Back to Dashboard</a>
                                <button type="button" onclick="window.print()" class="btn btn-print">🖨 Print / PDF</button>
                            </div>
                            <div style="display:flex;gap:10px;">
                                <button type="submit" name="decision" value="deny" class="btn btn-deny">✕ Deny</button>
                                <button type="submit" name="decision" value="approve" class="btn btn-approve">✓ Approve Quotation</button>
                            </div>
                        </div>
                    </form>
                {% else %}
                    <div class="status-banner {{quote.status}}">
                        This quotation has been <strong>{{quote.status|upper}}</strong> by the government.
                    </div>
                    <div class="btn-row" style="justify-content:center;">
                        <a href="/" class="btn btn-back">← Back to Dashboard</a>
                        <button type="button" onclick="window.print()" class="btn btn-print">🖨 Print / PDF</button>
                    </div>
                {% endif %}
            </div>
        </div>
    </body>
    </html>
    """
    return render_template_string(handle_quote_html, project=project, project_id=project_id, quote=quote)

# Serve uploaded images
@app.route("/uploads/<project_id>/<filename>")
def uploaded_file(project_id, filename):
    proj_dir = os.path.join(UPLOAD_ROOT, project_id)
    return send_from_directory(proj_dir, filename)

# ---------------------------
# HOME DASHBOARD
# ---------------------------
@app.route("/")
def home():
    if "role" not in session:
        return redirect("/login")

    role = session["role"]

    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Transparency Dashboard</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root{ --bg-a:#071033; --bg-b:#081222; --card:#071427; --glass: rgba(255,255,255,0.03); --accent-1: #60a5fa; --accent-2:#7dd3fc; --accent-3:#a78bfa; }
            *{box-sizing:border-box}
            body{margin:0;font-family:'Inter', 'Segoe UI', system-ui, -apple-system, Arial; background: linear-gradient(135deg,var(--bg-a), var(--bg-b)); color:#e6f6ff; -webkit-font-smoothing:antialiased;}
            header{padding:24px;text-align:center;background:linear-gradient(180deg, rgba(255,255,255,0.02), transparent);backdrop-filter: blur(6px);}
            header h1{margin:0;font-size:20px;letter-spacing:0.2px}
            header p{margin:6px 0 0 0;color:rgba(230,246,255,0.78)}
            .container{padding:28px;max-width:1200px;margin:0 auto}
            .card{background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));border-radius:14px;padding:18px;margin-bottom:18px;box-shadow: 0 8px 30px rgba(2,6,23,0.6);transition: transform 220ms ease, box-shadow 220ms ease}
            .card:hover{transform: translateY(-6px);box-shadow: 0 20px 50px rgba(2,6,23,0.7)}
            .btn{padding:10px 14px;border-radius:10px;font-weight:700;text-decoration:none;display:inline-block;border:0;cursor:pointer}
            .btn-blue{background:linear-gradient(90deg,var(--accent-1),var(--accent-3));color:#021124;box-shadow:0 10px 30px rgba(99,102,241,0.12)}
            .btn-green{background:linear-gradient(90deg,#34d399,#60a5fa);color:#021124}
            .btn-red{background:linear-gradient(90deg,#fb7185,#ef4444);color:#021124}
            .btn:active{transform: translateY(1px)}
            .analysis-grid{display:flex;gap:14px;flex-wrap:wrap}
            .chart-card{background:linear-gradient(180deg, rgba(255,255,255,0.015), rgba(255,255,255,0.01));padding:14px;border-radius:12px;flex:1;min-width:260px}
            .stat-row{display:flex;gap:10px;margin-bottom:10px}
            .stat{flex:1;background:linear-gradient(180deg, rgba(255,255,255,0.01), rgba(255,255,255,0.005));padding:10px;border-radius:10px;text-align:center}
            .stat strong{display:block;font-size:18px;color:#fff}
            .ledger-header{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px}
            .ledger-search{padding:10px;border-radius:10px;border:1px solid rgba(255,255,255,0.06);background:transparent;color:rgba(230,246,255,0.9);min-width:220px}
            .ledger-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px;margin-top:8px}
            .ledger-card{padding:14px;border-radius:12px;background:linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01));box-shadow:0 6px 18px rgba(2,6,23,0.5);border:1px solid rgba(255,255,255,0.05);transition:transform 180ms ease, box-shadow 180ms ease;display:flex;flex-direction:column;gap:8px}
            .ledger-card:hover{transform:translateY(-4px);box-shadow:0 20px 40px rgba(2,6,23,0.68)}
            .action-badge{padding:5px 9px;border-radius:8px;font-size:12px;font-weight:700;color:#071133;display:inline-block;letter-spacing:0.2px}
            .badge-created{background:#fef3c7}
            .badge-milestone{background:#bbf7d0}
            .badge-payment{background:#bfdbfe}
            .ledger-meta{display:flex;justify-content:space-between;align-items:center;margin-top:auto;padding-top:10px;border-top:1px solid rgba(255,255,255,0.05);font-size:12px;color:rgba(230,246,255,0.75)}
            .hash{font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;font-size:12px;color:#dbeafe;word-break:break-all}
            .copy-btn{background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.1);color:#fff;padding:4px 9px;border-radius:8px;cursor:pointer;font-size:12px;font-weight:600;transition:background 140ms ease, transform 140ms ease}
            .copy-btn:hover{background:rgba(255,255,255,0.1);transform:scale(1.02)}
            .projects-list{display:grid;gap:12px}
            @media(min-width:900px){.projects-list{grid-template-columns:repeat(2,1fr)}}
            .project-compact{display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between;padding:14px;border-radius:12px;background:linear-gradient(180deg, rgba(255,255,255,0.01), rgba(255,255,255,0.005));box-shadow:0 8px 26px rgba(2,6,23,0.45);position:relative;overflow:hidden}
            .project-compact::after{content:'';position:absolute;right:-60px;top:-60px;width:200px;height:200px;background:radial-gradient(circle at 30% 30%, rgba(125,211,252,0.06), transparent 30%), radial-gradient(circle at 70% 70%, rgba(167,139,250,0.04), transparent 30%);transform:rotate(15deg);pointer-events:none}
            .project-info{flex:1;min-width:260px}
            .project-title{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:0 0 6px 0;font-weight:700;font-size:15px}
            .project-meta{color:rgba(230,246,255,0.78);font-size:13px;display:flex;gap:12px;flex-wrap:wrap}
            .progress{background:rgba(255,255,255,0.03);border-radius:10px;overflow:hidden;height:12px;margin-top:10px}
            .progress-bar{height:100%;background:linear-gradient(90deg,#34d399,#60a5fa);width:0%;transition:width 900ms cubic-bezier(.2,.8,.2,1)}
            .project-actions{display:flex;flex-direction:column;gap:8px;align-items:flex-end;min-width:140px;z-index:2;position:relative}
            .muted{color:rgba(230,246,255,0.7);font-size:12px}
            .small-btn{padding:8px 10px;border-radius:10px;font-size:13px;text-decoration:none;color:#021124;cursor:pointer;border:0}
            .small-btn.green{background:linear-gradient(90deg,#6ee7b7,#60a5fa)}
            .small-btn.blue{background:linear-gradient(90deg,#60a5fa,#7c3aed);color:#fff}
            .project-badge{background:rgba(255,255,255,0.04);padding:6px 8px;border-radius:8px;font-weight:700;font-size:12px;color:#fff}
            .transactions{display:none;width:100%;flex-basis:100%;box-sizing:border-box}
            .transactions.show{display:block}
            .ledger-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px;margin-top:10px}
            .tx-card{padding:12px;border-radius:10px;background:linear-gradient(180deg, rgba(255,255,255,0.025), rgba(255,255,255,0.01));border:1px solid rgba(255,255,255,0.06);box-shadow:0 4px 16px rgba(2,6,23,0.45);display:flex;flex-direction:column;gap:8px;transition:transform 160ms ease, box-shadow 160ms ease}
            .tx-card:hover{transform:translateY(-2px);box-shadow:0 8px 24px rgba(2,6,23,0.6)}
            .tx-header{display:flex;justify-content:space-between;align-items:center;gap:8px;padding-bottom:6px;border-bottom:1px solid rgba(255,255,255,0.06)}
            .tx-title{font-weight:700;font-size:13px;color:#7dd3fc;display:flex;align-items:center;gap:6px}
            .tx-time{font-size:11px;color:rgba(230,246,255,0.65);white-space:nowrap}
            .tx-body{display:flex;flex-direction:column;gap:5px;font-size:12px}
            .tx-row{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;padding:2px 0}
            .tx-label{color:rgba(230,246,255,0.65);font-weight:600;font-size:11px;text-transform:capitalize}
            .tx-val{color:#e6f0ff;font-weight:500;text-align:right;word-break:break-word;max-width:65%}
            .tx-nested{background:rgba(255,255,255,0.02);border-radius:6px;padding:4px 6px;margin-top:2px;border:1px solid rgba(255,255,255,0.04);width:100%;box-sizing:border-box}
            .tx-nested-row{display:flex;justify-content:space-between;gap:6px;padding:2px 0;font-size:11px}
            .tx-footer{display:flex;justify-content:space-between;align-items:center;gap:8px;padding-top:6px;border-top:1px solid rgba(255,255,255,0.06);margin-top:auto;font-size:11px;color:rgba(230,246,255,0.6)}
            .tx-hash-wrap{display:flex;align-items:center;gap:6px}
        </style>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <script src="https://cdn.socket.io/4.5.4/socket.io.min.js"></script>
        <script>
            const socket = io();
            socket.on('refresh', function(data){
                try{ toast('Update: '+(data.msg||'')); }catch(e){}
                // reload shortly so UI reflects the latest state
                setTimeout(function(){ location.reload(); }, 900);
            });
        </script>
    </head>
    <body>
        <header>
            <h1>🚀 National Public Fund Transparency System</h1>
            <p>Logged in as: <strong>{{role}}</strong></p>
            <a href="/logout" class="btn btn-red">Logout</a>
        </header>
        <div class="container">
    <!-- header and container start -->

        {% if role == "government" %}
            <div class="card" style="display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap;">
                <div style="flex:1;min-width:320px;">
                    <h2>🏛 Government Controls</h2>
                    <form method="POST" action="/create_project" style="display:flex;flex-direction:column;gap:8px;max-width:480px;">
                        <input name="project_id" placeholder="Project ID" style="padding:8px;border-radius:8px;border:1px solid rgba(255,255,255,0.12);background:transparent;color:white;">
                        <input name="name" placeholder="Project Name" style="padding:8px;border-radius:8px;border:1px solid rgba(255,255,255,0.12);background:transparent;color:white;">
                        <input name="budget" placeholder="Budget" type="number" step="0.01" style="padding:8px;border-radius:8px;border:1px solid rgba(255,255,255,0.12);background:transparent;color:white;">
                        <select name="contractor" style="padding:8px;border-radius:8px;border:1px solid rgba(255,255,255,0.12);background:transparent;color:white;">
                            {% for c in available_contractors %}
                                <option value="{{c}}">{{c}}</option>
                            {% endfor %}
                        </select>
                        <button type="submit" class="btn btn-blue" style="width:160px;">Create Project</button>
                    </form>

                    <!-- Show pending funding requests to Government -->
                    <div style="margin-top:14px;">
                        <h3 style="margin:6px 0 8px 0;">🔎 Pending Funding Requests</h3>
                        {% for pid, req in funding_requests.items() %}
                            {% if req.status == 'pending' %}
                                <div style="background:rgba(0,0,0,0.16);padding:10px;border-radius:10px;margin-bottom:10px;">
                                    <div style="display:flex;justify-content:space-between;align-items:center;">
                                        <div><strong>{{pid}}</strong> &nbsp; <span style="color:rgba(255,255,255,0.75)">requested by {{req.requested_by}}</span></div>
                                        <div>
                                            <form method="POST" action="/approve_request/{{pid}}" style="display:inline;">
                                                <button class="btn btn-green" name="decision" value="approve">Approve</button>
                                            </form>
                                            <form method="POST" action="/approve_request/{{pid}}" style="display:inline;">
                                                <button class="btn btn-red" name="decision" value="deny">Deny</button>
                                            </form>
                                        </div>
                                    </div>
                                    <div style="display:flex;gap:8px;margin-top:8px;">
                                        <a href="/uploads/{{pid}}/{{req.before}}" target="_blank"><img src="/uploads/{{pid}}/{{req.before}}" style="width:140px;height:90px;object-fit:cover;border-radius:6px;"></a>
                                        <a href="/uploads/{{pid}}/{{req.after}}" target="_blank"><img src="/uploads/{{pid}}/{{req.after}}" style="width:140px;height:90px;object-fit:cover;border-radius:6px;"></a>
                                    </div>
                                </div>
                            {% endif %}
                        {% endfor %}

                        <!-- Show pending top-up requests -->
                        <h3 style="margin:6px 0 8px 0;">💰 Pending Top-up Requests</h3>
                        {% for pid, reqs in fund_requests.items() %}
                            {% for req in reqs %}
                                {% if req.status == 'pending' %}
                                    <div style="background:rgba(0,0,0,0.16);padding:10px;border-radius:10px;margin-bottom:10px;">
                                        <div style="display:flex;justify-content:space-between;align-items:center;">
                                            <div><strong>{{pid}}</strong> &nbsp; <span style="color:rgba(255,255,255,0.75)">requested by {{req.requested_by}}</span></div>
                                            <div style="display:flex;gap:6px;align-items:center;">
                                                <a href="/handle_topup/{{pid}}/{{req.id}}" class="btn btn-blue" style="padding:6px 12px;font-size:12px;">Review</a>
                                                <form method="POST" action="/handle_topup/{{pid}}/{{req.id}}" style="display:inline;">
                                                    <button class="btn btn-green" name="decision" value="approve">Approve</button>
                                                </form>
                                                <form method="POST" action="/handle_topup/{{pid}}/{{req.id}}" style="display:inline;">
                                                    <button class="btn btn-red" name="decision" value="deny">Deny</button>
                                                </form>
                                            </div>
                                        </div>
                                        <div style="margin-top:8px;">
                                            <strong>Amount:</strong> ₹{{req.amount}} <br>
                                            <strong>Message:</strong> {{req.message}}
                                        </div>
                                    </div>
                                {% endif %}
                            {% endfor %}
                        {% endfor %}

                        <!-- Show pending quotations -->
                        <h3 style="margin:12px 0 8px 0;">📄 Pending Quotations</h3>
                        {% for pid, qlist in quotations.items() %}
                            {% for q in qlist %}
                                {% if q.status == 'pending' %}
                                    <div style="background:rgba(0,0,0,0.16);padding:10px;border-radius:10px;margin-bottom:10px;">
                                        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                                            <div><strong>{{pid}}</strong> &nbsp; <span style="color:rgba(255,255,255,0.75)">{{q.company_name}}</span></div>
                                            <div style="display:flex;gap:6px;align-items:center;">
                                                <a href="/handle_quotation/{{pid}}/{{q.id}}" class="btn btn-blue" style="padding:6px 12px;font-size:12px;">Review</a>
                                                <form method="POST" action="/handle_quotation/{{pid}}/{{q.id}}" style="display:inline;">
                                                    <button class="btn btn-green" name="decision" value="approve">Approve</button>
                                                </form>
                                                <form method="POST" action="/handle_quotation/{{pid}}/{{q.id}}" style="display:inline;">
                                                    <button class="btn btn-red" name="decision" value="deny">Deny</button>
                                                </form>
                                            </div>
                                        </div>
                                        <div style="margin-top:8px;font-size:13px;">
                                            <strong>Estimated Total:</strong> <span style="color:#fbbf24;">₹{{q.total_cost}}</span> (incl. {{q.gst_percent}}% GST) &nbsp;|&nbsp;
                                            <strong>Valid:</strong> {{q.validity_period}} &nbsp;|&nbsp;
                                            <strong>Items:</strong> {{q['items']|length}}
                                        </div>
                                    </div>
                                {% endif %}
                            {% endfor %}
                        {% endfor %}
                    </div>
                </div>

                <div style="width:320px;">
                    <div class="analysis-grid">
                        <div class="chart-card">
                            <h4 style="margin:4px 0 8px 0;">📊 Project Analysis</h4>
                            <div class="stat-row">
                                <div class="stat"><div style="font-size:12px;color:rgba(255,255,255,0.7)">Total</div><strong>{{project_stats.total_projects}}</strong></div>
                                <div class="stat"><div style="font-size:12px;color:rgba(255,255,255,0.7)">Active</div><strong>{{project_stats.active_projects}}</strong></div>
                                <div class="stat"><div style="font-size:12px;color:rgba(255,255,255,0.7)">Completed</div><strong>{{project_stats.completed_projects}}</strong></div>
                            </div>
                            <canvas id="statusChart" width="300" height="180"></canvas>
                        </div>

                        <div class="chart-card">
                            <h4 style="margin:4px 0 8px 0;">💰 Budget Overview</h4>
                            <div class="stat-row" style="margin-bottom:10px;">
                                <div class="stat"><div style="font-size:12px;color:rgba(255,255,255,0.7)">Total Budget</div><strong>₹{{project_stats.total_budget}}</strong></div>
                                <div class="stat"><div style="font-size:12px;color:rgba(255,255,255,0.7)">Released</div><strong>₹{{project_stats.total_released}}</strong></div>
                            </div>
                            <canvas id="budgetChart" width="300" height="180"></canvas>
                        </div>
                    </div>
                </div>
            </div>
        {% endif %}

        <h2>📂 Active Projects</h2>

        {% if role == "public" %}
            <div class="projects-list">
                {% for pid, proj in projects.items() %}
                    <div class="project-compact project-card" onclick="openPublicModal('{{pid}}')">
                        <div class="project-info">
                            <div class="project-title">
                                <div style="display:flex;gap:8px;align-items:center;">
                                    <span style="font-size:14px;color:rgba(255,255,255,0.95)">{{proj.project_name}}</span>
                                    <span class="project-badge">{{pid}}</span>
                                </div>
                                <div class="muted">Contractor: {{ (contractors.get(pid).name) if contractors.get(pid) else '—' }}</div>
                            </div>
                            <div class="project-meta">
                                <div><strong>Total:</strong> ₹{{proj.total_budget}}</div>
                                <div><strong>Released:</strong> ₹{{proj.released_amount|round(2)}}</div>
                            </div>
                        </div>
                    </div>

                    <!-- Hidden details template for modal -->
                    <div id="details-{{pid}}" style="display:none;">
                        <h3>{{proj.project_name}} <small style="color:rgba(255,255,255,0.7)">{{pid}}</small></h3>
                        <p><strong>Contractor:</strong> {{ (contractors.get(pid).name) if contractors.get(pid) else '—' }}</p>
                        <p><strong>Work Done (completed milestones):</strong></p>
                        <ul>
                            {% for wl in work_logs.get(pid, []) %}
                                <li>{{ wl['milestone'] }} — completed at {{ wl['completed_at'] }} ({{ wl['days_taken'] }} days)</li>
                            {% endfor %}
                            {% if (work_logs.get(pid, []) | length) == 0 %}
                                <li>No completed work yet.</li>
                            {% endif %}
                        </ul>
                        <p><strong>Average Rating:</strong>
                            {% set rs = ratings.get(pid, []) %}
                            {% if rs and (rs|length) > 0 %}
                                {% set total = 0 %}
                                {% for r in rs %}
                                    {% set total = total + r['score'] %}
                                {% endfor %}
                                {{ (total / (rs|length)) | round(2) }} / 5 ({{ rs|length }} ratings)
                            {% else %}
                                No ratings yet.
                            {% endif %}
                        </p>
                        <hr>
                        <form method="POST" action="/rate/{{pid}}">
                            <label>Rate Contractor (1-5):</label><br>
                            <input type="number" name="score" min="1" max="5" required><br><br>
                            <label>Comment:</label><br>
                            <input type="text" name="comment" style="width:100%"><br><br>
                            <button type="submit" class="btn btn-blue">Submit Rating</button>
                        </form>
                    </div>
                {% endfor %}
            </div>
            <!-- modal -->
            <div id="publicModal" style="display:none; position:fixed; inset:0; background:rgba(0,0,0,0.6); align-items:center; justify-content:center; z-index:2000;">
                <div id="publicModalContent" style="max-width:720px; width:90%; background:linear-gradient(180deg,#0b1220,#071033); padding:18px; border-radius:12px; color:white; overflow:auto; max-height:80vh;">
                    <button onclick="closeModal()" style="float:right;" class="btn btn-red">Close</button>
                    <div id="publicModalBody"></div>
                </div>
            </div>
            <script>
                function openPublicModal(pid){
                    const tpl = document.getElementById('details-' + pid);
                    if(!tpl) return;
                    document.getElementById('publicModalBody').innerHTML = tpl.innerHTML;
                    document.getElementById('publicModal').style.display = 'flex';
                }
                function closeModal(){
                    document.getElementById('publicModal').style.display = 'none';
                }
            </script>
        {% else %}
            <div class="projects-list">
                {% for pid, proj in projects.items() %}
                    {# compute release percentage safely #}
                    {% set pct = (proj.released_amount / proj.total_budget * 100) if proj.total_budget else 0 %}
                    <div class="project-compact project-card" data-pid="{{pid}}">
                        <div class="project-info">
                            <div class="project-title">
                                <div style="display:flex;gap:8px;align-items:center;">
                                    <span style="font-size:14px;color:rgba(255,255,255,0.9)">{{proj.project_name}}</span>
                                    <span class="project-badge">{{pid}}</span>
                            </div>
                            <div class="muted">Contractor: {{ (contractors.get(pid).name) if contractors.get(pid) else '—' }}</div>
                        </div>

                        <div class="project-meta">
                            <div><strong>Total:</strong> ₹{{proj.total_budget}}</div>
                            <div><strong>Released:</strong> ₹{{proj.released_amount|round(2)}}</div>
                            <div><strong>Milestones:</strong> {{proj.completed_milestones|length}} / {{proj.milestones|length}}</div>
                        </div>

                        <div class="progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{{pct}}">
                            <div class="progress-bar" style="width: {{pct}}%;"></div>
                        </div>
                        <div class="muted" style="margin-top:6px;">Released: {{pct|round(1)}}%</div>
                    </div>

                    <div class="project-actions">
                        {% if role == "government" %}
                            <a href="/release/{{pid}}" class="small-btn green">Release Milestone</a>
                        {% endif %}
                        {% if role == "contractor" %}
                            <a href="/quotation/{{pid}}" class="small-btn" style="background:linear-gradient(90deg,#fbbf24,#f59e0b);color:#021124;font-weight:700;">Quotation</a>
                            <a href="/pay/{{pid}}" class="small-btn blue">Make Payment</a>
                            <a href="/request_topup/{{pid}}" class="small-btn green">Request Funds</a>
                        {% endif %}
                        <button class="small-btn" onclick="document.getElementById('tx-{{pid}}').classList.toggle('show'); document.getElementById('tx-{{pid}}').setAttribute('aria-hidden', document.getElementById('tx-{{pid}}').classList.contains('show') ? 'false' : 'true'); return false;">View Transactions</button>
                    </div>

                    <!-- hidden transactions for this project (kept compact) -->
                    <div id="tx-{{pid}}" class="transactions tx-small" aria-hidden="true" style="margin-top:12px;padding-top:12px;border-top:1px solid rgba(255,255,255,0.06);">
                        <div style="font-size:13px;font-weight:700;color:rgba(255,255,255,0.9);margin-bottom:10px;">Transactions for Project <strong>{{pid}}</strong>:</div>
                        <div class="ledger-grid">
                            {% for block in chain %}
                                {% if block.data is mapping and block.data.get('project_id') == pid %}
                                    {% set act = block.data.get('action', 'Transaction') %}
                                    <div class="tx-card" data-hash="{{block.hash}}">
                                        <div class="tx-header">
                                            <div class="tx-title">
                                                <span class="action-badge {% if 'Project' in act %}badge-created{% elif 'Milestone' in act %}badge-milestone{% elif 'Payment' in act %}badge-payment{% else %}badge-created{% endif %}">{{act}}</span>
                                            </div>
                                            <div class="tx-time">{{block.timestamp}}</div>
                                        </div>

                                        <div class="tx-body">
                                            {% for k, v in block.data.items() %}
                                                {% if k != 'action' %}
                                                    <div class="tx-row">
                                                        <span class="tx-label">{{ k.replace('_', ' ') }}:</span>
                                                        {% if v is mapping %}
                                                            <div class="tx-nested">
                                                                {% for nk, nv in v.items() %}
                                                                    <div class="tx-nested-row">
                                                                        <span class="tx-label">{{ nk.replace('_', ' ') }}:</span>
                                                                        <span class="tx-val">
                                                                            {% if nk in ['amount', 'budget', 'released_amount', 'attempted_amount', 'contractor_balance', 'remaining_balance'] and (nv is number) %}
                                                                                ₹{{ nv|round(2) }}
                                                                            {% else %}
                                                                                {{ nv }}
                                                                            {% endif %}
                                                                        </span>
                                                                    </div>
                                                                {% endfor %}
                                                            </div>
                                                        {% else %}
                                                            <span class="tx-val">
                                                                {% if k in ['amount', 'budget', 'released_amount', 'attempted_amount', 'contractor_balance', 'remaining_balance'] and (v is number) %}
                                                                    ₹{{ v|round(2) }}
                                                                {% else %}
                                                                    {{ v }}
                                                                {% endif %}
                                                            </span>
                                                        {% endif %}
                                                    </div>
                                                {% endif %}
                                            {% endfor %}
                                        </div>

                                        <div class="tx-footer">
                                            <div class="muted" title="{{block.previous_hash}}">prev: {{block.previous_hash[:12]}}...</div>
                                            <div class="tx-hash-wrap">
                                                <span class="hash" title="{{block.hash}}">hash: {{block.hash[:12]}}...</span>
                                                <button class="copy-btn" onclick="copyHash('{{block.hash}}', event)">Copy</button>
                                            </div>
                                        </div>
                                    </div>
                                {% endif %}
                            {% endfor %}
                        </div>
                    </div>
                </div>
            {% endfor %}
        </div>

        <div class="global-ledger">
            <div class="ledger-header">
                <h2 style="margin:0">⛓ Blockchain Ledger</h2>
                <div style="display:flex;gap:8px;align-items:center;">
                    <input id="ledgerSearch" class="ledger-search" placeholder="Search action / project id / recipient..." />
                    <button class="btn btn-blue" onclick="resetSearch()">Reset</button>
                </div>
            </div>

            <div id="ledgerCards" class="ledger-cards" aria-live="polite">
                {% for block in chain %}
                    <div class="ledger-card" data-index="{{block.index}}" data-action="{% if block.data is mapping %}{{block.data.get('action','')|lower}}{% else %}{% endif %}" data-pid="{% if block.data is mapping %}{{block.data.get('project_id','')|lower}}{% endif %}" data-recipient="{% if block.data is mapping and block.data.get('details') %}{{ (block.data.details.to if block.data.details is mapping else '') | lower }}{% endif %}">
                        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
                            <div style="display:flex;align-items:center;gap:10px;">
                                <div style="font-size:20px;">🔐</div>
                                <div>
                                    <div style="font-weight:800; font-size:15px; color:#fff;">Block {{block.index}}</div>
                                    <div style="font-size:12px; color:rgba(255,255,255,0.7)">{{block.timestamp}}</div>
                                </div>
                            </div>

                            <div style="text-align:right;">
                                {% if block.data is mapping %}
                                    {% set act = block.data.get('action','') %}
                                    <span class="action-badge {% if 'Project' in act %}badge-created{% elif 'Milestone' in act %}badge-milestone{% elif 'Payment' in act %}badge-payment{% else %}badge-created{% endif %}">{{act}}</span>
                                {% else %}
                                    <span class="action-badge badge-created">Info</span>
                                {% endif %}
                            </div>
                        </div>

                        <div style="margin-top:10px;">
                            {% if block.data is mapping %}
                                {% for k,v in block.data.items() %}
                                    {% if k != 'action' %}
                                        <div style="display:flex;justify-content:space-between;align-items:flex-start;padding:6px 0;border-bottom:1px dashed rgba(255,255,255,0.03);">
                                            <div style="color:rgba(255,255,255,0.75);font-weight:700;font-size:12px;text-transform:capitalize;">{{k.replace('_', ' ')}}</div>
                                            {% if v is mapping %}
                                                <div style="background:rgba(255,255,255,0.02);border-radius:6px;padding:4px 8px;border:1px solid rgba(255,255,255,0.04);max-width:60%;width:100%;">
                                                    {% for nk, nv in v.items() %}
                                                        <div style="display:flex;justify-content:space-between;gap:8px;padding:2px 0;font-size:11px;">
                                                            <span style="color:rgba(230,246,255,0.65);text-transform:capitalize;">{{nk.replace('_', ' ')}}:</span>
                                                            <span style="color:#e6f0ff;word-break:break-word;text-align:right;">
                                                                {% if nk in ['amount', 'budget', 'released_amount', 'attempted_amount', 'contractor_balance', 'remaining_balance'] and (nv is number) %}
                                                                    ₹{{nv|round(2)}}
                                                                {% else %}
                                                                    {{nv}}
                                                                {% endif %}
                                                            </span>
                                                        </div>
                                                    {% endfor %}
                                                </div>
                                            {% else %}
                                                <div style="color:#e6f0ff;max-width:60%;text-align:right;word-break:break-word;font-size:13px;">
                                                    {% if k in ['amount', 'budget', 'released_amount', 'attempted_amount', 'contractor_balance', 'remaining_balance'] and (v is number) %}
                                                        ₹{{v|round(2)}}
                                                    {% else %}
                                                        {{v}}
                                                    {% endif %}
                                                </div>
                                            {% endif %}
                                        </div>
                                    {% endif %}
                                {% endfor %}
                            {% else %}
                                <div class="small-note">{{block.data}}</div>
                            {% endif %}
                        </div>

                        <div class="ledger-meta">
                            <div class="hash">prev: {{block.previous_hash[:16]}}...</div>
                            <div>
                                <span class="hash">hash: {{block.hash[:16]}}...</span>
                                <button class="copy-btn" onclick="copyHash('{{block.hash}}', event)">Copy</button>
                            </div>
                        </div>
                    </div>
                {% endfor %}
            </div>
        </div>

        {% endif %}

        <script>
                // keep existing helpers
                 function copyHash(h, e){ e.stopPropagation(); if(navigator.clipboard){ navigator.clipboard.writeText(h).then(()=>{ toast('Hash copied'); }); } else { toast('Copy not supported'); } }
                 function resetSearch(){ document.getElementById('ledgerSearch').value=''; filterLedger(); }
                 document.addEventListener('DOMContentLoaded', ()=>{ const s = document.getElementById('ledgerSearch'); if(s) s.addEventListener('input', filterLedger); animateProgressBars(); });
                 function filterLedger(){
                     const q = document.getElementById('ledgerSearch').value.toLowerCase().trim();
                     document.querySelectorAll('#ledgerCards .ledger-card').forEach(card=>{
                         const text = ((card.dataset.action||'') + ' ' + (card.dataset.pid||'') + ' ' + (card.dataset.recipient||'')).toLowerCase();
                         card.style.display = (!q || text.includes(q)) ? '' : 'none';
                     });
                 }

                // small toast helper
                function toast(msg){ const el = document.createElement('div'); el.innerText = msg; el.style.position='fixed'; el.style.right='18px'; el.style.bottom='18px'; el.style.padding='10px 14px'; el.style.background='rgba(2,6,23,0.9)'; el.style.color='#fff'; el.style.borderRadius='10px'; el.style.boxShadow='0 8px 24px rgba(2,6,23,0.6)'; document.body.appendChild(el); setTimeout(()=>el.style.opacity='0',1400); setTimeout(()=>document.body.removeChild(el),2000); }

                // animate progress bars from 0 to their target (use aria-valuenow or inline style value present)
                function animateProgressBars(){ document.querySelectorAll('.project-compact').forEach(card=>{
                    const bar = card.querySelector('.progress-bar');
                    if(!bar) return; // calculate target width from inline style if present, else from aria
                    let target = 0;
                    const styleWidth = bar.getAttribute('style');
                    if(styleWidth){ const m = styleWidth.match(/width:\s*([0-9.]+)%/); if(m) target = parseFloat(m[1]); }
                    if(!target){ const parent = card.querySelector('[aria-valuenow]'); if(parent) target = parseFloat(parent.getAttribute('aria-valuenow')||0); }
                    if(!target) target = 0;
                    // start from 6% for nicer animation
                    bar.style.width = '6%';
                    setTimeout(()=>{ bar.style.width = target + '%'; }, 120 + (Math.random()*200));
                })}

                // allow clicking copy button without toggling parent tx-card
                document.addEventListener('click', function(e){
                    if(e.target && e.target.classList.contains('copy-btn')) {
                        // handled in copyHash; prevent further propagation
                        e.stopPropagation();
                    }
                });
            </script>

     </div>

     <footer>
         © 2026 Transparency Blockchain Prototype | AI Powered Fraud Detection
     </footer>

 </body>
 </html>
 """

    # compute project analytics for the analysis panel
    total_projects = len(projects)
    completed_projects = sum(1 for p in projects.values() if (p.released_amount >= p.total_budget) or (len(p.completed_milestones) == len(p.milestones)))
    active_projects = total_projects - completed_projects
    total_budget = sum(p.total_budget for p in projects.values()) if projects else 0
    total_released = sum(p.released_amount for p in projects.values()) if projects else 0
    avg_release_pct = round((total_released / total_budget * 100), 2) if total_budget else 0
    contractors_count = len(contractors)

    project_stats = {
        "total_projects": total_projects,
        "active_projects": active_projects,
        "completed_projects": completed_projects,
        "total_budget": total_budget,
        "total_released": total_released,
        "avg_release_pct": avg_release_pct,
        "contractors_count": contractors_count
    }

    return render_template_string(
        html,
        projects=projects,
        chain=blockchain.chain,
        role=role,
        available_contractors=available_contractors,
        project_stats=project_stats,
        contractors=contractors,
        funding_requests=funding_requests,
        fund_requests=fund_requests,
        quotations=quotations,
        work_logs=work_logs,
        ratings=ratings
    )


# ---------------------------
# VALIDATE
# ---------------------------
@app.route("/validate")
def validate():
    return jsonify({"Blockchain Valid": blockchain.is_chain_valid()})


# ---------------------------
# X-RAY SCANNING ROUTES
# ---------------------------
@app.route("/scan_bag", methods=["GET", "POST"])
def scan_bag():
    """Submit X-Ray image for bag scanning"""
    if request.method == "POST":
        xray_image = request.files.get("xray_image")
        bag_id = request.form.get("bag_id", "unknown").strip()
        location = request.form.get("location", "Terminal 1").strip()
        
        if not xray_image or not allowed_file(xray_image.filename):
            return jsonify({"success": False, "error": "Invalid or missing X-Ray image"}), 400
        
        # Generate scan ID
        scan_id = str(uuid.uuid4())[:8]
        
        # Save X-Ray image
        scan_dir = os.path.join(UPLOAD_ROOT, "scans", scan_id)
        os.makedirs(scan_dir, exist_ok=True)
        
        xray_filename = secure_filename(f"xray_{int(__import__('time').time())}_{xray_image.filename}")
        xray_path = os.path.join(scan_dir, xray_filename)
        xray_image.save(xray_path)
        
        # Run X-Ray detection
        detection_result = xray_detector.detect_objects(xray_path)
        
        if not detection_result["success"]:
            return jsonify({"success": False, "error": detection_result.get("error")}), 400
        
        detections = detection_result["detections"]
        
        # Format scan result
        scan_result = xray_detector.format_scan_result(
            {"scan_id": scan_id},
            detections
        )
        
        # Store scan
        scans[scan_id] = {
            "bag_id": bag_id,
            "location": location,
            "xray_image": xray_filename,
            "annotated_image": detection_result["output_path"],
            "detections": detections,
            "risk_score": scan_result["overall_risk"],
            "alert_level": scan_result["alert_level"],
            "decision": scan_result["decision"],
            "timestamp": scan_result["timestamp"],
            "status": "processed"
        }
        
        # Record on blockchain
        blockchain.add_block({
            "action": "X-Ray Bag Scanned",
            "scan_id": scan_id,
            "bag_id": bag_id,
            "location": location,
            "overall_risk": scan_result["overall_risk"],
            "alert_level": scan_result["alert_level"],
            "detected_items": len(detections),
            "decision": scan_result["decision"]
        })
        
        # Emit alert via WebSocket
        alert_data = {
            "scan_id": scan_id,
            "bag_id": bag_id,
            "risk_score": scan_result["overall_risk"],
            "alert_level": scan_result["alert_level"],
            "emoji": scan_result["alert_emoji"],
            "message": f"{scan_result['alert_emoji']} {scan_result['alert_level']} RISK - {scan_result['decision']}",
            "sound": xray_detector.get_alert_level(scan_result["overall_risk"]).get("sound")
        }
        
        try:
            socketio.emit('new_scan', alert_data, broadcast=True)
        except Exception:
            pass
        
        return jsonify({
            "success": True,
            "scan_id": scan_id,
            "risk_score": scan_result["overall_risk"],
            "alert_level": scan_result["alert_level"],
            "decision": scan_result["decision"],
            "detected_items": len(detections)
        })
    
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>X-Ray Bag Scanner</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root { --bg: #0a0e27; --accent: #00d4ff; }
            body { font-family: Inter, system-ui; background: var(--bg); color: #fff; margin: 0; padding: 20px; }
            .container { max-width: 600px; margin: 0 auto; }
            .card { background: rgba(255,255,255,0.05); padding: 30px; border-radius: 16px; }
            h1 { text-align: center; margin-bottom: 30px; }
            input, textarea { width: 100%; padding: 12px; margin: 10px 0; border-radius: 8px; border: 1px solid rgba(0,212,255,0.2); background: transparent; color: #fff; }
            button { width: 100%; padding: 14px; background: linear-gradient(90deg, var(--accent), #00ffff); color: #000; border: 0; border-radius: 8px; font-weight: bold; cursor: pointer; margin-top: 20px; }
            button:hover { opacity: 0.9; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="card">
                <h1>🛡️ X-Ray Bag Scanner</h1>
                <form id="scanForm" enctype="multipart/form-data">
                    <label>Bag ID:</label>
                    <input type="text" name="bag_id" placeholder="BAG-001" required>
                    
                    <label>Location:</label>
                    <input type="text" name="location" placeholder="Terminal 1 - Gate A5" required>
                    
                    <label>X-Ray Image:</label>
                    <input type="file" name="xray_image" accept="image/*" required>
                    
                    <button type="submit">🔍 Scan Bag</button>
                </form>
                <div id="result" style="margin-top: 20px; display: none;"></div>
            </div>
        </div>
        <script>
            document.getElementById('scanForm').addEventListener('submit', async (e) => {
                e.preventDefault();
                const formData = new FormData(e.target);
                const res = await fetch('/scan_bag', { method: 'POST', body: formData });
                const data = await res.json();
                const resultDiv = document.getElementById('result');
                if (data.success) {
                    resultDiv.innerHTML = `
                        <h2>✅ Scan Complete</h2>
                        <p>Scan ID: <strong>${data.scan_id}</strong></p>
                        <p>Risk Score: <strong>${data.risk_score}/100</strong></p>
                        <p>Alert Level: <strong>${data.alert_level}</strong></p>
                        <p>Decision: <strong>${data.decision}</strong></p>
                        <a href="/view_scan/${data.scan_id}" style="color: var(--accent); text-decoration: none;">View Details →</a>
                    `;
                } else {
                    resultDiv.innerHTML = `<h2>❌ Error: ${data.error}</h2>`;
                }
                resultDiv.style.display = 'block';
            });
        </script>
    </body>
    </html>
    """

@app.route("/view_scan/<scan_id>")
def view_scan(scan_id):
    """View detailed scan results with visual detection"""
    scan = scans.get(scan_id)
    if not scan:
        return "Scan not found", 404
    
    detections_html = "".join([
        f"""
        <div style="background: rgba(255,255,255,0.05); padding: 12px; border-radius: 8px; margin: 8px 0; border-left: 4px solid {'#ff0000' if d['category']=='illegal' else '#ffaa00' if d['category']=='suspicious' else '#00ff00'};">
            <strong>{d['object_name'].upper()}</strong> | Risk: {d['risk_score']}/100 | Confidence: {d['confidence']*100:.0f}%
        </div>
        """
        for d in scan["detections"]
    ])
    
    alert_color = "#ff0000" if scan["alert_level"] == "HIGH" else "#ffaa00" if scan["alert_level"] == "MEDIUM" else "#00ff00"
    
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Scan Result - {scan_id}</title>
        <style>
            body {{ font-family: Inter, system-ui; background: #0a0e27; color: #fff; margin: 0; padding: 20px; }}
            .container {{ max-width: 900px; margin: 0 auto; }}
            .alert-banner {{ background: {alert_color}20; border-left: 4px solid {alert_color}; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
            .alert-banner h1 {{ margin: 0; font-size: 24px; }}
            .details {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
            .image-section img {{ width: 100%; border-radius: 8px; }}
            .info-section h3 {{ margin-top: 0; }}
            .detection-list {{ background: rgba(255,255,255,0.03); padding: 15px; border-radius: 8px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="alert-banner">
                <h1>{{"🔴" if scan["alert_level"]=="HIGH" else "🟡" if scan["alert_level"]=="MEDIUM" else "🟢"}} {scan["alert_level"]} RISK</h1>
                <p>Decision: <strong>{scan["decision"]}</strong></p>
            </div>
            
            <div class="details">
                <div class="image-section">
                    <h3>Detection Output</h3>
                    <img src="/uploads/scans/{scan_id}/{scan['annotated_image']}" alt="Annotated scan">
                </div>
                
                <div class="info-section">
                    <h3>📋 Scan Details</h3>
                    <p><strong>Scan ID:</strong> {scan_id}</p>
                    <p><strong>Bag ID:</strong> {scan['bag_id']}</p>
                    <p><strong>Location:</strong> {scan['location']}</p>
                    <p><strong>Timestamp:</strong> {scan['timestamp']}</p>
                    <p><strong>Risk Score:</strong> <strong style="color: {alert_color}">{scan['risk_score']}/100</strong></p>
                    <p><strong>Items Detected:</strong> {len(scan['detections'])}</p>
                    
                    <h3>🔍 Detections</h3>
                    <div class="detection-list">
                        {detections_html if scan['detections'] else '<p>No threats detected.</p>'}
                    </div>
                    
                    <a href="/scan_bag" style="display: inline-block; margin-top: 20px; padding: 10px 20px; background: #00d4ff; color: #000; text-decoration: none; border-radius: 8px; font-weight: bold;">← Back to Scanner</a>
                </div>
            </div>
        </div>
    </body>
    </html>
    """

@app.route("/scans")
def list_scans():
    """View all scans with filtering"""
    if "role" not in session:
        return redirect("/login")
    
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>All X-Ray Scans</title>
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <style>
            :root { --bg-a: #071033; --bg-b: #081222; --accent: #60a5fa; }
            * { box-sizing: border-box; }
            body { margin: 0; font-family: 'Inter', system-ui; background: linear-gradient(135deg, var(--bg-a), var(--bg-b)); color: #e6f6ff; }
            header { padding: 24px; text-align: center; background: linear-gradient(180deg, rgba(255,255,255,0.02), transparent); }
            header h1 { margin: 0; font-size: 20px; }
            .container { padding: 28px; max-width: 1200px; margin: 0 auto; }
            .filters { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
            input, select { padding: 10px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.12); background: transparent; color: white; }
            .scans-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
            .scan-card { background: linear-gradient(180deg, rgba(255,255,255,0.02), rgba(255,255,255,0.01)); padding: 16px; border-radius: 12px; cursor: pointer; transition: transform 220ms ease; }
            .scan-card:hover { transform: translateY(-4px); }
            .scan-card strong { display: block; font-size: 14px; margin-bottom: 8px; }
            .risk-badge { padding: 4px 8px; border-radius: 6px; font-size: 12px; font-weight: bold; display: inline-block; margin-top: 8px; }
            .risk-high { background: #ff4444; }
            .risk-medium { background: #ffaa00; }
            .risk-low { background: #00cc44; }
            .btn { padding: 10px 14px; border-radius: 8px; background: linear-gradient(90deg, var(--accent), #7c3aed); color: #021124; text-decoration: none; display: inline-block; font-weight: bold; cursor: pointer; border: 0; }
        </style>
        <script src="https://cdn.socket.io/4.5.4/socket.io.min.js"></script>
        <script>
            const socket = io();
            socket.on('new_scan', function(data) {
                location.reload();
            });
        </script>
    </head>
    <body>
        <header>
            <h1>🛡️ X-Ray Scan History</h1>
            <a href="/" class="btn" style="margin-top: 12px;">← Back to Dashboard</a>
        </header>
        <div class="container">
            <div class="filters">
                <input type="text" id="bagFilter" placeholder="Filter by Bag ID..." />
                <select id="riskFilter">
                    <option value="">All Risk Levels</option>
                    <option value="HIGH">High Risk</option>
                    <option value="MEDIUM">Medium Risk</option>
                    <option value="LOW">Low Risk</option>
                </select>
                <button class="btn" onclick="resetFilters()">Reset Filters</button>
            </div>
            
            <div class="scans-grid" id="scansGrid">
                {% for sid, scan in scans.items() %}
                    <div class="scan-card" onclick="location.href='/view_scan/{{sid}}';" data-bag="{{scan.bag_id|lower}}" data-risk="{{scan.alert_level}}">
                        <strong>{{ scan.bag_id }}</strong>
                        <div style="font-size: 12px; color: rgba(230,246,255,0.75);">{{ scan.location }}</div>
                        <div style="font-size: 12px; color: rgba(230,246,255,0.7); margin-top: 6px;">{{ scan.timestamp }}</div>
                        <div style="font-size: 12px; color: rgba(230,246,255,0.75); margin-top: 8px;">Items: {{ scan.detections|length }}</div>
                        <span class="risk-badge {% if scan.alert_level == 'HIGH' %}risk-high{% elif scan.alert_level == 'MEDIUM' %}risk-medium{% else %}risk-low{% endif %}">{{ scan.alert_level }} - {{ scan.risk_score }}/100</span>
                    </div>
                {% endfor %}
            </div>
        </div>
        <script>
            document.getElementById('bagFilter').addEventListener('input', filterScans);
            document.getElementById('riskFilter').addEventListener('change', filterScans);
            
            function filterScans() {
                const bagQ = document.getElementById('bagFilter').value.toLowerCase();
                const riskQ = document.getElementById('riskFilter').value;
                document.querySelectorAll('.scan-card').forEach(card => {
                    const bagMatch = !bagQ || card.dataset.bag.includes(bagQ);
                    const riskMatch = !riskQ || card.dataset.risk === riskQ;
                    card.style.display = bagMatch && riskMatch ? '' : 'none';
                });
            }
            
            function resetFilters() {
                document.getElementById('bagFilter').value = '';
                document.getElementById('riskFilter').value = '';
                filterScans();
            }
        </script>
    </body>
    </html>
    """
    
    return render_template_string(html, scans=scans)

# ---------------------------
# RATING ROUTE
# ---------------------------
@app.route("/rate/<project_id>", methods=["POST"])
def rate_project(project_id):
    """Public user rates a contractor on a project"""
    if session.get("role") != "public":
        return "Unauthorized"
    
    project = projects.get(project_id)
    if not project:
        return "Project not found"
    
    try:
        score = int(request.form.get("score", 0))
        if score < 1 or score > 5:
            return "Invalid score. Must be 1-5."
    except:
        return "Invalid score"
    
    comment = request.form.get("comment", "").strip()
    ts = datetime.datetime.utcnow().isoformat()
    
    rating = {
        "score": score,
        "comment": comment,
        "ts": ts
    }
    
    ratings.setdefault(project_id, []).append(rating)
    
    # Record on blockchain
    blockchain.add_block({
        "action": "Contractor Rated",
        "project_id": project_id,
        "score": score,
        "comment": comment,
        "rated_by": "public"
    })
    
    try:
        socketio.emit('refresh', {'msg': f'New rating for {project_id}'}, broadcast=True)
    except Exception:
        pass
    
    return redirect("/")

# ---------------------------
# ERROR HANDLERS
# ---------------------------
@app.errorhandler(404)
def page_not_found(e):
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>404 Not Found</title>
        <style>
            body { font-family: Inter, system-ui; background: #0a0e27; color: #fff; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
            .container { text-align: center; }
            h1 { font-size: 48px; margin: 0; }
            p { color: rgba(255,255,255,0.7); margin: 10px 0; }
            a { color: #60a5fa; text-decoration: none; font-weight: bold; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>404</h1>
            <p>Page not found</p>
            <a href="/">← Back to Home</a>
        </div>
    </body>
    </html>
    """, 404

@app.errorhandler(500)
def internal_error(e):
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>500 Server Error</title>
        <style>
            body { font-family: Inter, system-ui; background: #0a0e27; color: #fff; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
            .container { text-align: center; }
            h1 { font-size: 48px; margin: 0; color: #ff4444; }
            p { color: rgba(255,255,255,0.7); margin: 10px 0; }
            a { color: #60a5fa; text-decoration: none; font-weight: bold; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>500</h1>
            <p>Server error occurred</p>
            <a href="/">← Back to Home</a>
        </div>
    </body>
    </html>
    """, 500

# ---------------------------
# RUN APPLICATION
# ---------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("RENDER") is None
    socketio.run(app, host="0.0.0.0", port=port, debug=debug, allow_unsafe_werkzeug=True)
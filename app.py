import os, sqlite3, uuid, io
from PIL import Image, UnidentifiedImageError
from dotenv import load_dotenv
from extra_translations import TE
from hindi_translations import HI
from flask import send_from_directory, abort, g
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

BASE=os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE,".env"))
DB=os.path.join(BASE,"smart_city.db")
app=Flask(__name__)
app.config["MAX_CONTENT_LENGTH"]=6*1024*1024
UPLOAD=os.path.join(BASE,"uploads")
os.makedirs(UPLOAD,exist_ok=True)
app.secret_key=os.environ.get("SECRET_KEY","local-dev-change-this")
def connect():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init_db():
    with connect() as c:
        c.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT,email TEXT UNIQUE,password TEXT,role TEXT DEFAULT 'citizen')")
        c.execute("""CREATE TABLE IF NOT EXISTS complaints(id INTEGER PRIMARY KEY,ticket TEXT UNIQUE,user_id INTEGER,category TEXT,description TEXT,location TEXT,status TEXT DEFAULT 'Pending',created TEXT)""")
        cols={r["name"] for r in c.execute("PRAGMA table_info(complaints)")}
        for name,typ in [("photo","TEXT"),("photo_check","TEXT"),("latitude","REAL"),("longitude","REAL")]:
            if name not in cols: c.execute(f"ALTER TABLE complaints ADD COLUMN {name} {typ}")
        if not c.execute("SELECT id FROM users WHERE email='admin@smartcity.local'").fetchone():
            c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",("Demo Admin","admin@smartcity.local",generate_password_hash("Admin@123"),"admin"))
def logged(fn):
    @wraps(fn)
    def w(*a,**k):
        if not session.get("uid"): return redirect(url_for("citizen_login"))
        return fn(*a,**k)
    return w
def admin(fn):
    @wraps(fn)
    def w(*a,**k):
        if session.get("role")!="admin": return redirect(url_for("admin_login"))
        return fn(*a,**k)
    return w
def classify(s):
    s=s.lower()
    rules={"Road / Pothole":["pothole","road","crack"],"Garbage":["garbage","waste","trash"],"Water Leakage":["leak","pipe burst"],"Streetlight":["streetlight","street light","lamp"],"Drainage":["drain","sewage"]}
    return next((cat for cat,words in rules.items() if any(x in s for x in words)),"Other")
@app.route("/")
def home(): return render_template("home.html")
@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        try:
            with connect() as c: c.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",(request.form["name"],request.form["email"].lower(),generate_password_hash(request.form["password"])))
            flash("Account created. Please log in."); return redirect(url_for("citizen_login"))
        except sqlite3.IntegrityError: flash("Email already registered.")
    return render_template("register.html")
@app.route("/login", methods=["GET", "POST"])
@app.route("/citizen/login", methods=["GET", "POST"])
def citizen_login():
    return role_login("citizen")

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    return role_login("admin")

def role_login(role):
    if request.method == "POST":
        with connect() as c:
            u = c.execute("SELECT * FROM users WHERE email=? AND role=?", (request.form["email"].strip().lower(), role)).fetchone()
        if u and check_password_hash(u["password"], request.form["password"]):
            lang=session.get("lang", "en")
            session.clear()
            session.update(lang=lang, uid=u["id"], name=u["name"], role=u["role"])
            return redirect(url_for("admin_page" if role == "admin" else "dashboard"))
        flash("Invalid credentials for this portal.")
    return render_template("login.html", role=role)
@app.route("/logout")
def logout():
    lang=session.get("lang", "en"); session.clear(); session["lang"]=lang
    return redirect(url_for("home"))
@app.route("/report",methods=["GET","POST"])
@logged
def report():
    if session.get("role") != "citizen": return redirect(url_for("admin_page"))
    if request.method=="POST":
        desc=request.form["description"].strip(); loc=request.form["location"].strip()
        if len(desc)<8 or not loc: flash("Please enter a clear description and location."); return render_template("report.html")
        ticket="SC-"+uuid.uuid4().hex[:8].upper()
        lat=lon=None
        try:
            a=request.form.get("latitude","").strip(); b=request.form.get("longitude","").strip()
            if a or b:
                lat=float(a); lon=float(b)
                if not (-90<=lat<=90 and -180<=lon<=180): raise ValueError()
        except ValueError:
            flash("Enter valid latitude and longitude, or leave both blank."); return render_template("report.html")
        photo=None; check="No photo"
        f=request.files.get("photo")
        if f and f.filename:
            try:
                data=f.read()
                with Image.open(io.BytesIO(data)) as im:
                    if im.format not in ("JPEG","PNG") or im.width*im.height>16000000: raise ValueError()
                    im.verify()
                with Image.open(io.BytesIO(data)) as im:
                    im.load()
                    photo=uuid.uuid4().hex+".png"
                    im.convert("RGB").save(os.path.join(UPLOAD,photo),"PNG")
                check="Image validated; awaiting admin review"
            except (ValueError, OSError, Image.DecompressionBombError):
                flash("Please upload a valid JPEG or PNG image (max 6 MB)."); return render_template("report.html")
        with connect() as c: c.execute("INSERT INTO complaints(ticket,user_id,category,description,location,created,photo,photo_check,latitude,longitude) VALUES(?,?,?,?,?,?,?,?,?,?)",(ticket,session["uid"],classify(desc),desc,loc,datetime.now().strftime("%Y-%m-%d %H:%M"),photo,check,lat,lon))
        flash("Report saved. Ticket: "+ticket); return redirect(url_for("dashboard"))
    return render_template("report.html")
@app.route("/dashboard")
@logged
def dashboard():
    if session.get("role") != "citizen": return redirect(url_for("admin_page"))
    with connect() as c: rows=c.execute("SELECT * FROM complaints WHERE user_id=? ORDER BY id DESC",(session["uid"],)).fetchall()
    return render_template("dashboard.html",rows=rows)
@app.route("/admin")
@logged
@admin
def admin_page():
    with connect() as c: rows=c.execute("SELECT complaints.*,users.name AS citizen FROM complaints JOIN users ON users.id=complaints.user_id ORDER BY complaints.id DESC").fetchall()
    return render_template("admin.html",rows=rows)
@app.route("/update/<int:i>",methods=["POST"])
@logged
@admin
def update(i):
    st=request.form["status"]
    if st in ["Pending","In Progress","Resolved"]:
        with connect() as c:
            old=c.execute("SELECT complaints.*,users.email FROM complaints JOIN users ON users.id=complaints.user_id WHERE complaints.id=?",(i,)).fetchone()
            c.execute("UPDATE complaints SET status=? WHERE id=?",(st,i))
    return redirect(url_for("admin_page"))

@app.route("/photo/<name>")
@logged
def photo_file(name):
    with connect() as c:
        row=c.execute("SELECT user_id FROM complaints WHERE photo=?",(name,)).fetchone()
    if not row or (session.get("role")!="admin" and row["user_id"]!=session["uid"]): abort(404)
    return send_from_directory(UPLOAD,name)

@app.route("/review/<int:i>",methods=["POST"])
@logged
@admin
def review(i):
    decision=request.form.get("decision")
    if decision in ("Photo verified","Photo rejected"):
        with connect() as c: c.execute("UPDATE complaints SET photo_check=? WHERE id=? AND photo IS NOT NULL",(decision,i))
    return redirect(url_for("admin_page"))

@app.route("/language/<lang>")
def language(lang):
    if lang in ("en","te","hi"): session["lang"]=lang
    return redirect(request.args.get("next") if request.args.get("next", "").startswith("/") and not request.args.get("next", "").startswith("//") else url_for("home"))

@app.context_processor
def translations():
    words={
    "en":{},
    "te":{"Report an Issue":"సమస్యను నివేదించండి","Description":"వివరణ","Location / landmark":"ప్రదేశం / గుర్తు","Submit Report":"నివేదిక సమర్పించండి","Citizen Dashboard":"పౌరుల డాష్‌బోర్డ్","Admin Dashboard":"అడ్మిన్ డాష్‌బోర్డ్","My Reports":"నా నివేదికలు","Citizen Login":"పౌరుల లాగిన్","Admin Login":"అడ్మిన్ లాగిన్","Citizen Registration":"పౌరుల నమోదు","Log Out":"లాగ్ అవుట్","Report an Issue":"సమస్యను నివేదించండి"},
    "hi":{"Report an Issue":"समस्या दर्ज करें","Description":"विवरण","Location / landmark":"स्थान / पहचान","Submit Report":"रिपोर्ट जमा करें","Citizen Dashboard":"नागरिक डैशबोर्ड","Admin Dashboard":"प्रशासक डैशबोर्ड","My Reports":"मेरी रिपोर्ट","Citizen Login":"नागरिक लॉगिन","Admin Login":"प्रशासक लॉगिन","Citizen Registration":"नागरिक पंजीकरण","Log Out":"लॉग आउट"}}
    words["te"].update(TE)
    words["hi"].update(HI)
    def tr(s):
        lang=session.get("lang","en")
        if s.startswith("Report saved. Ticket: "):
            prefix={"te":"నివేదిక సేవ్ అయింది. టికెట్: ","hi":"रिपोर्ट सहेजी गई। टिकट: "}.get(lang,"Report saved. Ticket: ")
            return prefix+s[len("Report saved. Ticket: "):]
        return words.get(lang,{}).get(s,s)
    return {"tr":tr}
init_db()
if __name__=="__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)

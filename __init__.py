# -*- coding: utf-8 -*-
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, abort, session
import pymysql, os

datasources_bp = Blueprint("datasources", __name__, url_prefix="/datasources")

# --- MySQL repo bağlantısı ---
def get_repo_conn():
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "app_user"),
        password=os.getenv("MYSQL_PASSWORD", "app_user"),
        database=os.getenv("MYSQL_DB", "repo"),
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True
    )

ALLOWED_DB_TYPES = {"oracle", "mssql", "postgres", "mysql"}
ALLOWED_AUTH = {"sql", "windows"}

def require_login():
    if "user" not in session:
        return redirect(url_for("auth.login"))

def require_not_viewer():
    u = session.get("user") or {}
    if u.get("role", "viewer") == "viewer":
        abort(403)

# ---------------------- LIST ----------------------
@datasources_bp.route("/", methods=["GET"])
def list_datasources():
    rl = require_login()
    if rl: return rl

    sql = """
        SELECT ds_id, ds_name, db_type, host, port, username,
               oracle_service_name, oracle_sid
        FROM datasources
        ORDER BY ds_name
    """
    with get_repo_conn() as con, con.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
    return render_template("datasources/list.html", rows=rows)

# ---------------------- NEW -----------------------
@datasources_bp.route("/new", methods=["GET","POST"])
def new_datasource():
    rl = require_login();  
    if rl: return rl
    require_not_viewer()

    if request.method == "POST":
        f = request.form

        db_type = (f.get("db_type") or "").lower()
        auth_mode = (f.get("auth_mode") or "sql").lower()

        if db_type not in ALLOWED_DB_TYPES:
            flash(f"Invalid db_type: {db_type}", "error")
            return render_template("datasources/forms.html", item=None)
        if auth_mode not in ALLOWED_AUTH:
            flash(f"Invalid auth_mode: {auth_mode}", "error")
            return render_template("datasources/forms.html", item=None)

        # Oracle doğrulaması (isteğe bağlı ama faydalı)
        if db_type == "oracle" and not ((f.get("oracle_service_name") or "").strip() or (f.get("oracle_sid") or "").strip()):
            flash("Oracle için service_name veya SID girilmeli.", "error")
            return render_template("datasources/forms.html", item=None)

        sql = """
          INSERT INTO datasources
          (ds_name, description, db_type, host, port,
           auth_mode, domain, username, password,
           instance_name, database_name,
           oracle_service_name, oracle_sid,
           connection_property, custom_url)
          VALUES
          (%s,%s,%s,%s,%s,
           %s,%s,%s,%s,
           %s,%s,
           %s,%s,
           %s,%s)
        """

        vals = (
            f.get("ds_name"),
            (f.get("description") or None),
            db_type,
            f.get("host"),
            int(f.get("port")),
            auth_mode,
            (f.get("domain") or None),
            (f.get("username") or None),
            (f.get("password") or None),
            (f.get("instance_name") or None),
            (f.get("database_name") or None),
            (f.get("oracle_service_name") or None),
            (f.get("oracle_sid") or None),
            (f.get("connection_property") or None),
            (f.get("custom_url") or None),
        )

        with get_repo_conn() as con, con.cursor() as cur:
            cur.execute(sql, vals)
        flash("Datasource created.", "success")
        return redirect(url_for("datasources.list_datasources"))

    return render_template("datasources/forms.html", item=None)

# ---------------------- EDIT ----------------------
@datasources_bp.route("/<int:ds_id>/edit", methods=["GET","POST"])
def edit_datasource(ds_id):
    rl = require_login()
    if rl: return rl
    require_not_viewer()

    with get_repo_conn() as con, con.cursor() as cur:
        cur.execute("SELECT * FROM datasources WHERE ds_id=%s", (ds_id,))
        item = cur.fetchone()
        if not item:
            abort(404)

        if request.method == "POST":
            f = request.form

            db_type = (f.get("db_type") or "").lower()
            auth_mode = (f.get("auth_mode") or "sql").lower()
            if db_type not in ALLOWED_DB_TYPES:
                flash(f"Invalid db_type: {db_type}", "error")
                return render_template("datasources/forms.html", item=item)
            if auth_mode not in ALLOWED_AUTH:
                flash(f"Invalid auth_mode: {auth_mode}", "error")
                return render_template("datasources/forms.html", item=item)
            if db_type == "oracle" and not ((f.get("oracle_service_name") or "").strip() or (f.get("oracle_sid") or "").strip()):
                flash("Oracle için service_name veya SID girilmeli.", "error")
                return render_template("datasources/forms.html", item=item)

            pwd_clause = ""
            params = [
                f.get("ds_name"),
                (f.get("description") or None),
                db_type,
                f.get("host"),
                int(f.get("port")),
                auth_mode,
                (f.get("domain") or None),
                (f.get("username") or None),
                # password isteğe bağlı
                (f.get("instance_name") or None),
                (f.get("database_name") or None),
                (f.get("oracle_service_name") or None),
                (f.get("oracle_sid") or None),
                (f.get("connection_property") or None),
                (f.get("custom_url") or None),
                ds_id
            ]

            if (f.get("password") or "").strip():
                pwd_clause = ", password=%s"
                params.insert(8, f.get("password"))  # username'den sonra gelecek şekilde

            sql = f"""
              UPDATE datasources SET
                ds_name=%s,
                description=%s,
                db_type=%s,
                host=%s,
                port=%s,
                auth_mode=%s,
                domain=%s,
                username=%s
                {pwd_clause},
                instance_name=%s,
                database_name=%s,
                oracle_service_name=%s,
                oracle_sid=%s,
                connection_property=%s,
                custom_url=%s
              WHERE ds_id=%s
            """

            with get_repo_conn() as con2, con2.cursor() as cur2:
                cur2.execute(sql, params)

            flash("Datasource updated.", "success")
            return redirect(url_for("datasources.list_datasources"))

    return render_template("datasources/forms.html", item=item)

# ---------------------- DELETE --------------------
@datasources_bp.route("/<int:ds_id>/delete", methods=["POST"])
def delete_datasource(ds_id):
    rl = require_login()
    if rl: return rl
    require_not_viewer()

    with get_repo_conn() as con, con.cursor() as cur:
        cur.execute("DELETE FROM datasources WHERE ds_id=%s", (ds_id,))
    flash("Datasource deleted.", "success")
    return redirect(url_for("datasources.list_datasources"))

# ---------------------- CHECK ---------------------
@datasources_bp.route("/<int:ds_id>/check", methods=["POST"])
def check_datasource(ds_id):
    rl = require_login()
    if rl:
        if request.headers.get("X-Requested-With") == "fetch":
            return jsonify({"ok": False, "message": "Login required"}), 401
        return rl
    if (session.get("user") or {}).get("role") == "viewer":
        return jsonify({"ok": False, "message": "Not allowed for viewer."}), 403

    with get_repo_conn() as con, con.cursor() as cur:
        cur.execute("SELECT * FROM datasources WHERE ds_id=%s", (ds_id,))
        ds = cur.fetchone()
        if not ds:
            return jsonify({"ok": False, "message": "Datasource not found."}), 404

    try:
        msg = _do_check(ds)
        return jsonify({"ok": True, "message": msg})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500

# ------------------- Connection tests ---------------
def _do_check(ds: dict) -> str:
    db_type = (ds.get("db_type") or "").lower()
    host = ds.get("host")
    port = int(ds.get("port") or 0)
    user = ds.get("username")
    pwd  = ds.get("password")

    if db_type == "oracle":
        _check_oracle(host, port or 1521, user, pwd, ds.get("oracle_service_name"), ds.get("oracle_sid"))
        return "Oracle connection OK"
    elif db_type == "mssql":
        _check_sqlserver(host, port or 1433, user, pwd, ds.get("domain"), ds.get("auth_mode"))
        return "SQL Server connection OK"
    elif db_type in {"postgres","mysql"}:
        return f"{db_type} is not yet supported by 'Check' button."
    else:
        raise RuntimeError(f"Unsupported db_type: {db_type}")

def _check_oracle(host, port, user, pwd, service_name, sid):
    import oracledb
    if service_name:
        dsn = oracledb.makedsn(host=host, port=port, service_name=service_name)
    elif sid:
        dsn = oracledb.makedsn(host=host, port=port, sid=sid)
    else:
        raise RuntimeError("Oracle requires service_name or SID.")
    conn = oracledb.connect(user=user, password=pwd, dsn=dsn, timeout=5)
    cur = conn.cursor()
    cur.execute("select 1 from dual"); cur.fetchone()
    cur.close(); conn.close()

def _check_sqlserver(host, port, user, pwd, domain=None, auth_mode="sql"):
    import pyodbc
    server = f"{host},{port}" if port else host
    if (auth_mode or "sql").lower() == "windows":
        uid = f"{domain}\\{user}" if domain else user
        conn_str = f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={server};Trusted_Connection=Yes;UID={uid};DATABASE=master;TrustServerCertificate=Yes"
    else:
        conn_str = f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={server};UID={user};PWD={pwd};DATABASE=master;TrustServerCertificate=Yes"
    conn = pyodbc.connect(conn_str, timeout=5)
    cur = conn.cursor()
    cur.execute("SELECT 1"); cur.fetchone()
    cur.close(); conn.close()

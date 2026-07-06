from flask import Flask, render_template, request, jsonify, redirect, session, flash, send_file,url_for
import sqlite3
import os
import uuid
import noisereduce as nr
import librosa
import soundfile as sf
import time
import psutil
import warnings
from pyannote.audio import Pipeline
from datetime import datetime
from reportlab.pdfgen import canvas
from deep_translator import GoogleTranslator
#from googletrans import Translator
from faster_whisper import WhisperModel
from pydub.effects import normalize




#from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
from pydub import AudioSegment
from werkzeug.utils import secure_filename
from flask_socketio import SocketIO, emit, join_room, leave_room




app = Flask(__name__)

transcriber_model = WhisperModel(
    "large-v3",
    device="cpu",
    compute_type="int8"
)
app.config["TEMPLATES_AUTO_RELOAD"] = True

app.secret_key = "secret123"

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="threading"
)

UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = "static/profile_photos"
# ---------------- MONITORING VARIABLES ---------------- #

active_users = set()

ongoing_uploads = []

processing_tasks = []
# ---------------- WEBRTC ROOMS ---------------- #

rooms = {}
user_sessions = {}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------------- WHISPER MODEL ---------------- #


# ---------------- SPEAKER DIARIZATION ---------------- #

import os
from pyannote.audio import Pipeline

pipeline = Pipeline.from_pretrained(
    "pyannote/speaker-diarization-3.1",
    use_auth_token=os.getenv("HF_TOKEN")
)
# ---------------- INDICTRANS2 MODEL ---------------- #




import torch
import torchaudio
#from transformers import AutoProcessor, AutoModelForCTC



#model_name = "ai4bharat/indic-conformer-600m-multilingual"


#processor = AutoProcessor.from_pretrained(
    #model_name
#)

#asr_model = AutoModelForCTC.from_pretrained(
    #model_name
#)
# ---------------- TRANSLATOR ----------#
def translate_text(text, target_lang="hin_Deva"):

    tokenizer.src_lang = "eng_Latn"

    inputs = tokenizer(
        text,
        return_tensors="pt"
    )

    outputs = translation_model.generate(
        **inputs,
        forced_bos_token_id=tokenizer.convert_tokens_to_ids(target_lang),
        max_length=256
    )

    translated_text = tokenizer.batch_decode(
        outputs,
        skip_special_tokens=True
    )[0]

    return translated_text


# ---------------- DATABASE ---------------- #

def create_table():

    conn = sqlite3.connect('users.db')

    cur = conn.cursor()

    # CREATE USERS TABLE
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname TEXT,
            email TEXT UNIQUE,
            password TEXT,
            role TEXT DEFAULT 'user',
            status TEXT DEFAULT 'active',
            profile_photo TEXT
        )
    """)

    conn.commit()

    conn.close()

    print("Users table created successfully")


# CALL FUNCTION
create_table()

warnings.filterwarnings("ignore", category=FutureWarning)
# ---------------- AUDIO TABLE ---------------- #

def create_audio_table():

    conn = sqlite3.connect('users.db')

    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS audios(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            filepath TEXT,
            uploaded_by TEXT
        )
    """)

    conn.commit()

    conn.close()

    print("Audios table created successfully")


# CALL FUNCTION
create_audio_table()

#-------PTION TABLE ---------------- #

def create_history_table():

    conn = sqlite3.connect('users.db')

    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS history(

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            username TEXT,

            audio_file TEXT,

            transcription TEXT,

            translation TEXT,

            language TEXT,

            upload_time TEXT
        )
    ''')

    conn.commit()

    conn.close()

create_history_table()
# ---------------- HOME ---------------- #

@app.route("/")
@app.route("/home")
def home():
    return render_template("home.html")



# ---------------- SIGNUP ---------------- #

@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        fullname = request.form["fullname"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]

        conn = sqlite3.connect("users.db")
        cur = conn.cursor()

        try:

            cur.execute("""
                INSERT INTO users(fullname, email, password, role)
                VALUES (?, ?, ?, ?)
            """, (fullname, email, password, role))

            conn.commit()

            flash("Signup Successful!", "success")

            return redirect("/login")

        except Exception as e:

            print(e)

            flash("Email already exists!", "error")

            return redirect("/signup")

        finally:

            conn.close()

    return render_template("signup.html")

# ---------------- LOGIN ---------------- #

# ---------------- LOGIN ---------------- #

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("users.db")

        cur = conn.cursor()

        cur.execute("""
            SELECT * FROM users
            WHERE email=? AND password=?
        """, (email, password))

        user = cur.fetchone()

        conn.close()

        print(user)

        if user:

            # CHECK BLOCKED USER
            if user[5] == "blocked":

                return "Your account is blocked!"

            session["user"] = user[1]
            session["user_id"] = user[0]
            session["role"] = user[4]

            # ACTIVE USER
            active_users.add(user[1])

            # ADMIN
            if user[4] == "admin":

                return redirect("/admin")

            # NORMAL USER
            else:

                return redirect("/user")

        else:

            return "Invalid Email or Password"

    return render_template("login.html")



# ---------------- ADMIN PAGE ---------------- #

@app.route("/admin")
def admin():

    # ADMIN CHECK
    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    return render_template(
        "admin.html",
       active_users=len(active_users)
    )

@app.route("/manage_users")
def manage_users():

    # ADMIN CHECK
    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        SELECT * FROM users
    """)

    users = cur.fetchall()

    conn.close()

    return render_template(
        "manage_users.html",
        users=users,
        active_users=active_users
    )
# ---------------- DELETE USER ---------------- #

@app.route("/delete_user/<int:user_id>")
def delete_user(user_id):

    # ADMIN CHECK
    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        DELETE FROM users
        WHERE id=?
    """, (user_id,))

    conn.commit()

    conn.close()

    flash("User Deleted Successfully!", "success")

    return redirect("/manage_users")

# ---------------- BLOCK USER ---------------- #

@app.route("/block_user/<int:user_id>")
def block_user(user_id):

    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        UPDATE users
        SET status='blocked'
        WHERE id=?
    """, (user_id,))

    conn.commit()

    conn.close()

    flash("User Blocked Successfully!", "success")

    return redirect("/manage_users")

# ---------------- UNBLOCK USER ---------------- #

@app.route("/unblock_user/<int:user_id>")
def unblock_user(user_id):

    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        UPDATE users
        SET status='active'
        WHERE id=?
    """, (user_id,))

    conn.commit()

    conn.close()

    flash("User Unblocked Successfully!", "success")

    return redirect("/manage_users")

# ---------------- EDIT USER ROLE ---------------- #

@app.route("/edit_role/<int:user_id>", methods=["POST"])
def edit_role(user_id):

    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    new_role = request.form["role"]

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        UPDATE users
        SET role=?
        WHERE id=?
    """, (new_role, user_id))

    conn.commit()

    conn.close()

    flash("User Role Updated!", "success")

    return redirect("/manage_users")

# ---------------- ADMIN AUDIO MANAGEMENT ---------------- #

@app.route("/manage_audios")
def manage_audios():

    # ADMIN CHECK
    if "role" not in session or session["role"] != "admin":

        return redirect("/login")


    conn = sqlite3.connect("users.db")

    cur = conn.cursor()


    cur.execute("""
        SELECT * FROM audios
        ORDER BY id DESC
    """)


    audios = cur.fetchall()

    conn.close()


    return render_template(
        "manage_audios.html",
        audios=audios
    )

    # ---------------- DOWNLOAD AUDIO ---------------- #

@app.route("/download_audio/<int:audio_id>")
def download_audio(audio_id):

    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        SELECT * FROM audios
        WHERE id=?
    """, (audio_id,))

    audio = cur.fetchone()

    conn.close()

    if audio:

        return send_file(
            audio[2],
            as_attachment=True
        )

    return "Audio Not Found"

    # ---------------- DELETE AUDIO ---------------- #

@app.route("/delete_audio/<int:audio_id>")
def delete_audio(audio_id):

    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        SELECT * FROM audios
        WHERE id=?
    """, (audio_id,))

    audio = cur.fetchone()

    if audio:

        filepath = audio[2]

        # DELETE FILE FROM FOLDER
        if os.path.exists(filepath):

            os.remove(filepath)

        # DELETE FROM users.db
        cur.execute("""
            DELETE FROM audios
            WHERE id=?
        """, (audio_id,))

        conn.commit()

    conn.close()

    flash("Audio Deleted Successfully!", "success")

    return redirect("/manage_audios")

    # ---------------- SERVE AUDIO FILES ---------------- #

@app.route('/uploads/<filename>')
def uploaded_file(filename):

    return send_file(
        os.path.join(UPLOAD_FOLDER, filename),
        mimetype="audio/wav"
    )


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

def fix_indian_script(text, language):


    if language == "te":

        text = transliterate(
            text,
            sanscript.DEVANAGARI,
            sanscript.TELUGU
        )


    elif language == "kn":

        text = transliterate(
            text,
            sanscript.DEVANAGARI,
            sanscript.KANNADA
        )


    elif language == "ta":

        text = transliterate(
            text,
            sanscript.DEVANAGARI,
            sanscript.TAMIL
        )


    elif language == "ml":

        text = transliterate(
            text,
            sanscript.DEVANAGARI,
            sanscript.MALAYALAM
        )


    return text



# ---------------- PROCESS AUDIO ---------------- #
@app.route('/process_audio', methods=['POST'])
def process_audio():

    try:

        if 'audio' not in request.files:

            return jsonify({
                "transcription": "No Audio Uploaded"
            })


        # ---------------- RECEIVE AUDIO ---------------- #

        audio_file = request.files['audio']


        audio_language = request.form.get(
            "language",
            None
        )


        reference_text = request.form.get(
            "reference_text",
            ""
        )


        # ---------------- TRACK UPLOAD ---------------- #

        ongoing_uploads.append({

            "file": audio_file.filename,

            "status": "Uploading",

            "time": datetime.now().strftime("%H:%M:%S")

        })


        filename = (
            str(uuid.uuid4())
            + "_"
            + secure_filename(audio_file.filename)
        )


        filepath = os.path.join(
            UPLOAD_FOLDER,
            filename
        )


        audio_file.save(filepath)


        print("Audio Saved")



        # ---------------- CONVERT WAV ---------------- #

        wav_path = filepath.rsplit(".",1)[0] + ".wav"


        audio_segment = AudioSegment.from_file(
            filepath
        )


        print(
            "Original duration:",
            audio_segment.duration_seconds
        )


        audio_segment = normalize(
            audio_segment
        )


        audio_segment = audio_segment.high_pass_filter(
            80
        )


        audio_segment = (
            audio_segment
            .set_channels(1)
            .set_frame_rate(16000)
            .set_sample_width(2)
        )


        audio_segment.export(
            wav_path,
            format="wav"
        )



        print(
            "Converted duration:",
            AudioSegment.from_file(
                wav_path
            ).duration_seconds
        )


        print(
            "WAV size:",
            os.path.getsize(wav_path),
            "bytes"
        )



        ongoing_uploads[-1]["status"] = "Completed"




        # ---------------- SAVE AUDIO INFO ---------------- #

        conn = sqlite3.connect(
            "users.db"
        )

        cur = conn.cursor()


        cur.execute("""

            INSERT INTO audios

            (
                filename,
                filepath,
                uploaded_by
            )

            VALUES (?, ?, ?)

        """,

        (

            audio_file.filename,

            filepath,

            session.get(
                "user",
                "Unknown"
            )

        ))


        conn.commit()

        conn.close()


        language_code = None

        if audio_language not in [None, "", "auto"]:

            language_code = audio_language

        # ---------------- CHUNK TRANSCRIPTION ---------------- #

        print("Starting transcription...")

        segments, info = transcriber_model.transcribe(
            wav_path,
            language=language_code,
            beam_size=10,
            best_of=5,
            temperature=0,
            vad_filter=True,
            condition_on_previous_text=True
        )

        detected_language = info.language

        full_text = ""
        segment_list = []
        confidence_values = []

        for segment in segments:

            print(
                "SEGMENT:",
                segment.start,
                segment.end,
                segment.text
            )

            full_text += segment.text.strip() + " "

            segment_list.append({
                "start": segment.start,
                "end": segment.end,
                "text": segment.text
            })

            if hasattr(segment, "avg_logprob"):
                confidence_values.append(
                    min(max(segment.avg_logprob + 1, 0), 1)
                )

        text = full_text.strip()



        # ---------------- SCRIPT CLEANING ---------------- #

        text = fix_indian_script(

            text,

            detected_language

        )
        # -------- REMOVE REPEATED WORDS / PHRASES -------- #

        words = text.split()

        clean_words = []

        repeat_count = 0


        for word in words:

            if clean_words and word == clean_words[-1]:

                repeat_count += 1

                if repeat_count < 2:

                    clean_words.append(word)

            else:

                repeat_count = 0

                clean_words.append(word)



        text = " ".join(clean_words)



        # remove repeated 2-4 word phrases

        for _ in range(3):

            words = text.split()

            for size in range(4, 1, -1):

                for i in range(len(words)-size*2):

                    first = words[i:i+size]

                    second = words[i+size:i+size*2]


                    if first == second:

                        del words[i+size:i+size*2]


            text = " ".join(words)

        # ---------------- KANNADA FIX ---------------- #

        from transformers import pipeline


        corrector = pipeline(
            "text2text-generation",
            model="google/mt5-small"
        )


        result = corrector(
            text,
            max_length=512
        )


        text = result[0]["generated_text"]




        # ---------------- CONFIDENCE ---------------- #

        if confidence_values:


            transcription_accuracy = round(

                (

                    sum(confidence_values)

                    /

                    len(confidence_values)

                )
                *
                100,

                2

            )


        else:


            transcription_accuracy = None




        print(
            "Confidence:",
            transcription_accuracy,"%"
        )



        print(
            "Detected Language:",
            detected_language
        )




        session["source_language"] = (

            detected_language

        )




        # ---------------- DELETE CHUNKS ---------------- #

        for file in chunk_files:

            try:

                os.remove(file)

            except:

                pass




        # ---------------- SAVE HISTORY ---------------- #

        current_time = datetime.now().strftime(

            "%d-%m-%Y %I:%M:%S %p"

        )



        conn = sqlite3.connect(
            "users.db"
        )


        cur = conn.cursor()



        cur.execute("""

            INSERT INTO history

            (

                username,

                audio_file,

                transcription,

                translation,

                language,

                upload_time

            )

            VALUES (?, ?, ?, ?, ?, ?)

        """,

        (

            session.get(
                "user"
            ),

            audio_file.filename,

            text,

            "Not Translated",

            detected_language,

            current_time

        ))



        history_id = cur.lastrowid


        session["history_id"] = history_id



        conn.commit()

        conn.close()




        # ---------------- RESPONSE ---------------- #

        return jsonify({

            "transcription":

                text,


            "language":

                detected_language,


            "confidence":

                transcription_accuracy,


            "segments":

                segment_list

        })



    except Exception as e:


        print(
            "ERROR:",
            str(e)
        )


        return jsonify({

            "transcription":"",

            "language":"unknown",

            "error":

                str(e)

        })
     # ---------------- TRANSCRIPTION HISTORY ---------------- #

@app.route("/transcription_history")
def transcription_history():

    if "role" not in session or session["role"] != "admin":
        return redirect("/login")

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT *
        FROM history
        ORDER BY id DESC
        """)

    history = cur.fetchall()

    print(history)

    conn.close()

    return render_template(
        "transcription_history.html",
        history=history
    )
# ---------------- SPEAKER DIARIZATION ---------------- #

# ---------------- SPEAKER DIARIZATION ---------------- #

@app.route('/speaker_diarization', methods=['POST'])
def speaker_diarization():

    try:

        # ---------------- CHECK AUDIO ---------------- #

        if 'audio' not in request.files:

            return jsonify({
                "transcription": "No audio uploaded"
            })

        audio = request.files['audio']

        filepath = os.path.join(
            UPLOAD_FOLDER,
            audio.filename
        )

        audio.save(filepath)

        print("Audio Saved")

        # ---------------- CONVERT TO WAV ---------------- #

        wav_path = os.path.join(
            UPLOAD_FOLDER,
            "temp_audio.wav"
        )

        sound = AudioSegment.from_file(filepath)

        sound = sound.set_channels(1)

        sound = sound.set_frame_rate(16000)

        sound.export(
            wav_path,
            format="wav"
        )

        print("Audio Converted To WAV")

        # ---------------- START DIARIZATION ---------------- #

        print("Starting Speaker Diarization...")

        diarization = pipeline(wav_path)

        print("Speaker Diarization Completed")

        diarization_result = diarization

        sound = AudioSegment.from_wav(wav_path)

        full_transcription = ""

        previous_speaker = None
        combined_text = ""

        count = 1

        # ---------------- LOOP THROUGH SPEAKERS ---------------- #

        for segment, _, speaker in diarization_result.itertracks(yield_label=True):

            start = segment.start
            end = segment.end

            duration = end - start

            print("\n----------------------------")
            print(f"Segment {count}")
            print(f"Speaker : {speaker}")
            print(f"Start   : {start:.2f}s")
            print(f"End     : {end:.2f}s")
            print("----------------------------")

            count += 1

            # Skip very tiny segments

            if duration < 0.5:

                print("Skipped Small Segment")
                continue

            # ---------------- CUT AUDIO ---------------- #

            audio_segment = sound[
                int(start * 1000):int(end * 1000)
            ]

            import uuid

            chunk_path = os.path.join(
                UPLOAD_FOLDER,
                f"{uuid.uuid4()}_{speaker}_{start:.2f}.wav"
            )

            audio_segment.export(
                chunk_path,
                format="wav"
            )

            print("Audio Chunk Saved:", chunk_path)

            # ---------------- WHISPER ---------------- #

            result = model.transcribe(
                chunk_path,
                fp16=False
            )

            text = result["text"].strip()

            print("Transcribed Text:", text)

            if text == "":
                continue

            # ---------------- MERGE SAME SPEAKER ---------------- #

            if speaker == previous_speaker:

                combined_text += " " + text

            else:

                if previous_speaker is not None:

                    full_transcription += (
                        f"{previous_speaker}: "
                        f"{combined_text}\n\n"
                    )

                previous_speaker = speaker
                combined_text = text

        # ---------------- ADD LAST SPEAKER ---------------- #

        if previous_speaker is not None:

            full_transcription += (
                f"{previous_speaker}: "
                f"{combined_text}\n\n"
            )

        # ---------------- FINAL OUTPUT ---------------- #

        print("\nFinal Speaker-wise Transcription Ready")
        print(full_transcription)

        return jsonify({
            "transcription": full_transcription
        })

    except Exception as e:

        print("ERROR:", str(e))

        return jsonify({
            "transcription": "Speaker diarization failed"
        })

# ---------------- TRANSLATE ROUTE ---------------- #

@app.route('/translate_text', methods=['POST'])
def translate_text_model():

    try:

        text = request.form.get("text")

        target_language = request.form.get("language")


        print("Text:", text)
        print("Target:", target_language)



        translated_text = GoogleTranslator(
            source="auto",
            target=target_language
        ).translate(text)



        history_id = session.get("history_id")


        if history_id:


            conn = sqlite3.connect("users.db")

            cur = conn.cursor()


            cur.execute("""

            UPDATE history

            SET translation=?, language=?

            WHERE id=?

            """,

            (
                translated_text,
                target_language,
                history_id
            ))


            conn.commit()

            conn.close()



        return jsonify({

            "translation": translated_text

        })



    except Exception as e:


        print(
            "Translation Error:",
            e
        )


        return jsonify({

            "translation":
            "Translation Failed"

        })
@app.route("/language_analytics")
def language_analytics():

    # Admin Access Only
    if "role" not in session or session["role"] != "admin":
        return redirect("/login")

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    # =========================
    # Most Used Language
    # =========================
    cur.execute("""
    SELECT language, COUNT(*) as total
    FROM history
    WHERE translation != 'Not Translated'
    GROUP BY language
    ORDER BY total DESC
    LIMIT 1
""")

    most_used_language = cur.fetchone()

    if most_used_language is None:
        most_used_language = ("No Data", 0)

    # =========================
    # Total Translation Count
    # =========================
    cur.execute("""
    SELECT COUNT(*)
    FROM history
    WHERE translation != 'Not Translated'
""")

    translation_count = cur.fetchone()[0]

    # =========================
    # Active Users 
    # =========================
    cur.execute("""
        SELECT COUNT(DISTINCT username)
        FROM history
    """)

    active_users = cur.fetchone()[0]

    # =========================
    # Daily Uploads 
    # =========================
    cur.execute("""
        SELECT
        SUBSTR(upload_time, 1, 10) as day,
        COUNT(*)
        FROM history
        WHERE upload_time IS NOT NULL
        GROUP BY day
        ORDER BY day DESC
    """)

    daily_uploads = cur.fetchall()

    conn.close()

    return render_template(
        "language_analytics.html",
        most_used_language=most_used_language,
        translation_count=translation_count,
        active_users=active_users,
        daily_uploads=daily_uploads
    )

@app.route('/monitor')
def admin_monitor():

    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    cpu_usage = psutil.cpu_percent(interval=1)

    memory = psutil.virtual_memory()

    ram_usage = memory.percent

    disk = psutil.disk_usage('/')

    return render_template(
        "monitor.html",

        active_user_count=len(active_users),

        active_user_list=list(active_users),

        uploads=ongoing_uploads,

        processing=processing_tasks,

        cpu=cpu_usage,

        ram=ram_usage,

        disk=disk.percent
    )

# ---------------- USER DASHBOARD ---------------- #

@app.route("/user")
def user_dashboard():

    if "user" not in session:

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        SELECT profile_photo
        FROM users
        WHERE id=?
    """, (session["user_id"],))

    photo = cur.fetchone()

    conn.close()

    user_photo = None

    if photo:
        user_photo = photo[0]

    return render_template(
        "user.html",
        user_photo=user_photo
    )


# ---------------- PROFILE PAGE ---------------- #

@app.route("/profile")
def profile():

    if "user_id" not in session:

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        SELECT
            id,
            fullname,
            email,
            profile_photo
        FROM users
        WHERE id=?
    """, (session["user_id"],))

    user = cur.fetchone()

    conn.close()
    print(user)
    return render_template(
        "profile.html",
        user=user
    )

@app.route("/update_profile", methods=["POST"])
def update_profile():

    if "user_id" not in session:

        return redirect("/login")

    fullname = request.form["fullname"]

    email = request.form["email"]

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        UPDATE users
        SET fullname=?,
            email=?
        WHERE id=?
    """, (

        fullname,
        email,
        session["user_id"]

    ))

    conn.commit()

    conn.close()

    flash(
        "Profile Updated Successfully!",
        "success"
    )

    return redirect("/profile")

    if "user_id" not in session:
        return redirect("/login")

    name = request.form["fullname"]
    email = request.form["email"]

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    cur.execute("""
        UPDATE users
        SET fullname=?, email=?
        WHERE id=?
    """, (name, email, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Profile updated successfully")

    return redirect("/profile")

# ---------------- CHANGE PASSWORD ---------------- #

@app.route("/change_password", methods=["POST"])
def change_password():

    if "user_id" not in session:

        return redirect("/login")

    old_password = request.form["old_password"]

    new_password = request.form["new_password"]

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    # GET CURRENT PASSWORD

    cur.execute("""
        SELECT password
        FROM users
        WHERE id=?
    """, (session["user_id"],))

    current_password = cur.fetchone()[0]

    # VALIDATE OLD PASSWORD

    if old_password != current_password:

        flash(
            "Old password is incorrect!",
            "danger"
        )

        conn.close()

        return redirect("/profile")

    # UPDATE PASSWORD

    cur.execute("""
        UPDATE users
        SET password=?
        WHERE id=?
    """, (new_password, session["user_id"]))

    conn.commit()

    conn.close()

    flash(
        "Password changed successfully!",
        "success"
    )

    return redirect("/profile")

    if "user_id" not in session:
        return redirect("/login")

    old_password = request.form["old_password"]
    new_password = request.form["new_password"]

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT password FROM users
        WHERE id=?
    """, (session["user_id"],))

    user = cur.fetchone()

    if user[0] == old_password:

        cur.execute("""
            UPDATE users
            SET password=?
            WHERE id=?
        """, (new_password, session["user_id"]))

        conn.commit()

        flash("Password changed successfully")

    else:
        flash("Old password incorrect")

    conn.close()

    return redirect("/profile")

# ---------------- UPLOAD PROFILE PHOTO ---------------- #

# ---------------- UPLOAD PROFILE PHOTO ---------------- #
@app.route("/upload_photo", methods=["POST"])
def upload_photo():

    if "user_id" not in session:
        return redirect("/login")
    photo = request.files["photo"]

    if photo:

        # FILE NAME ONLY

        filename = photo.filename
         
        # FOLDER

        folder = os.path.join(
            app.root_path,
            "static",
            "profile_photos"
        )

        os.makedirs(folder, exist_ok=True)

        # SAVE FILE

        filepath = os.path.join(
            folder,
            filename
        )

        photo.save(filepath)

        # SAVE ONLY FILE NAME IN users.db

        conn = sqlite3.connect("users.db")

        cur = conn.cursor()

        cur.execute("""
            UPDATE users
            SET profile_photo=?
            WHERE id=?
        """, (filename, session["user_id"]))

        conn.commit()

        conn.close()

        flash(
            "Profile photo uploaded successfully!",
            "success"
        )

    return redirect("/profile")

    if "user_id" not in session:

        return redirect("/login")

    photo = request.files["photo"]

    if photo:

        profile_folder = os.path.join(
            app.root_path,
            "static",
            "profile_photos"
        )

        os.makedirs(profile_folder, exist_ok=True)

        filename = photo.filename

        filepath = os.path.join(
            profile_folder,
            filename
        )

        photo.save(filepath)

        conn = sqlite3.connect("users.db")

        cur = conn.cursor()

        cur.execute("""
            UPDATE users
            SET profile_photo=?
            WHERE id=?
        """, (filename, session["user_id"]))

        conn.commit()

        conn.close()

        flash(
            "Profile photo uploaded successfully!",
            "success"
        )

    return redirect("/profile")

    if "user_id" not in session:

        return redirect("/login")

    # GET FILE

    photo = request.files["photo"]

    if photo:

        # CREATE FOLDER IF NOT EXISTS

        profile_folder = os.path.join(
            app.root_path,
            "static",
            "profile_photos"
        )

        os.makedirs(profile_folder, exist_ok=True)

        # SECURE FILE NAME

        filename = photo.filename

        # FULL FILE PATH

        filepath = os.path.join(
            profile_folder,
            filename
        )

        # SAVE PHOTO

        photo.save(filepath)

        # SAVE FILE NAME IN users.db

        conn = sqlite3.connect("users.db")

        cur = conn.cursor()

        cur.execute("""
            UPDATE users
            SET profile_photo=?
            WHERE id=?
        """, (filename, session["user_id"]))

        conn.commit()

        conn.close()

        flash(
            "Profile photo uploaded successfully!",
            "success"
        )

    return redirect("/profile")

# ---------------- USER HISTORY ---------------- #
@app.route("/my_history")
def my_history():

    if "user" not in session:

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    # CURRENT LOGGED-IN USER
    username = session["user"]

    cur.execute("""

        SELECT
            id,
            username,
            audio_file,
            transcription,
            translation,
            language,
            upload_time

        FROM history

        WHERE username = ?

        ORDER BY id DESC

    """, (username,))

    history = cur.fetchall()

    print(history)

    conn.close()  

    return render_template(
        "my_history.html",
        history=history
    )
# ---------------- DELETE USER HISTORY ---------------- #

@app.route("/delete_history/<int:history_id>")
def delete_history(history_id):

    if "user" not in session:

        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    # DELETE ONLY USER'S OWN HISTORY

    cur.execute("""
        DELETE FROM history
        WHERE id=?
        AND username=?
    """, (history_id, session["user"]))

    conn.commit()

    conn.close()

    flash(
        "History deleted successfully!",
        "success"
    )

    return redirect("/my_history")

# ---------------- REAL-TIME MONITORING DASHBOARD ---------------- #

@app.route("/monitor")
def monitor():

    # ADMIN CHECK
    if "role" not in session or session["role"] != "admin":

        return redirect("/login")

    # CPU USAGE
    cpu = psutil.cpu_percent(interval=1)

    # RAM USAGE
    ram = psutil.virtual_memory().percent

    # DISK USAGE
    disk = psutil.disk_usage('/').percent

    return render_template(

        "monitor.html",

        # ACTIVE USERS
        active_user_count=len(active_users),
        active_user_list=list(active_users),

        # UPLOADS
        uploads=ongoing_uploads,

        # PROCESSING
        processing=processing_tasks,

        # SERVER LOAD
        cpu=cpu,
        ram=ram,
        disk=disk

    )
@app.route("/user")
def user():

    if "user_id" not in session:
        return redirect("/login")

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    user_id = session["user_id"]

    # TOTAL UPLOADS
    cur.execute("""
        SELECT COUNT(*)
        FROM history
        WHERE user_id=?
    """, (user_id,))

    total_uploads = cur.fetchone()[0]

    # TOTAL TRANSLATIONS
    cur.execute("""
        SELECT COUNT(*)
        FROM history
        WHERE user_id=?
        AND translation IS NOT NULL
        AND translation != ''
    """, (user_id,))

    total_translations = cur.fetchone()[0]

    conn.close()

    return render_template(
        "user.html",
        total_uploads=total_uploads,
        total_translations=total_translations
    )


@app.route("/waveform/<filename>")
def waveform(filename):

    audio_path = os.path.join("static/uploads", filename)

    return render_template(
        "waveform.html",
        audio_file=filename
    )

@app.route('/processing')
def processing():

    if "user" not in session:
        return redirect("/login")

    return render_template("processing.html")


@app.route('/meeting')
def meeting():

    if "user" not in session:
        return redirect("/login")

    return render_template("meeting.html")


@app.route('/recording')
def recording():

    if "user" not in session:

        return redirect("/login")

    return render_template(
        "recording.html"
    )

from datetime import datetime
@app.route('/save_recording', methods=['POST'])
def save_recording():

    try:

        if 'audio' not in request.files:
            return jsonify({
                "error": "No audio file received"
            }), 400

        audio = request.files['audio']

        filename = f"meeting_{int(time.time())}.wav"

        filepath = os.path.join(
            UPLOAD_FOLDER,
            filename
        )

        audio.save(filepath)

        print("Saved:", filepath)

        return jsonify({
            "success": True,
            "filename": filename,
            "filepath": filepath
        })

    except Exception as e:

        print("Save Error:", str(e))

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route("/merge_audio", methods=["POST"])
def merge_audio():

    from pydub import AudioSegment
    import os

    files = request.files.getlist(
        "speaker_audio"
    )

    merged = AudioSegment.empty()

    for file in files:

        path = os.path.join(
            "temp",
            file.filename
        )

        file.save(path)

        audio = AudioSegment.from_file(path)

        merged += audio

    output_path = "static/merged.wav"

    merged.export(
        output_path,
        format="wav"
    )

    return jsonify({
        "audio_url":
        "/static/merged.wav"
    })



@app.route('/interface')
def interface():
    return render_template('interface.html')

from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from flask import send_file
import os


@app.route("/download_pdf/<int:id>")
def download_pdf(id):

    conn = sqlite3.connect("users.db")

    cur = conn.cursor()

    cur.execute("""
        SELECT transcription, translation, language
        FROM history
        WHERE id=?
    """,(id,))


    data = cur.fetchone()

    conn.close()


    if not data:
        return "No record found"


    transcription = data[0] or ""
    translation = data[1] or ""
    language = data[2]


    pdf_path = f"static/report_{id}.pdf"



    # -------- FONT SELECTION -------- #

    if language == "kn":

        font_path = "fonts/NotoSansKannada-Regular.ttf"


    elif language == "hi":

        font_path = "fonts/NotoSansDevanagari-Regular.ttf"


    elif language == "ta":

        font_path = "fonts/NotoSansTamil-Regular.ttf"


    elif language == "te":

        font_path = "fonts/NotoSansTelugu-Regular.ttf"


    elif language == "ml":

        font_path = "fonts/NotoSansMalayalam-Regular.ttf"


    else:

        font_path = "fonts/NotoSans-Regular.ttf"



    # Register font only once

    if "Noto" not in pdfmetrics.getRegisteredFontNames():

        pdfmetrics.registerFont(
            TTFont(
                "Noto",
                font_path
            )
        )



    # -------- CREATE PDF -------- #

    doc = SimpleDocTemplate(
        pdf_path,
        rightMargin=50,
        leftMargin=50,
        topMargin=50,
        bottomMargin=50
    )


    styles = getSampleStyleSheet()


    style = ParagraphStyle(

        "Unicode",

        parent=styles["Normal"],

        fontName="Noto",

        fontSize=12,

        leading=18

    )


    title = ParagraphStyle(

        "Title",

        parent=styles["Heading2"],

        fontName="Noto",

        fontSize=16

    )



    content=[]


    content.append(
        Paragraph(
            "Speech Transcription Report",
            title
        )
    )


    content.append(
        Spacer(1,20)
    )


    content.append(
        Paragraph(
            "Transcription:",
            style
        )
    )


    content.append(
        Paragraph(
            transcription.replace("\n","<br/>"),
            style
        )
    )


    content.append(
        Spacer(1,20)
    )


    content.append(
        Paragraph(
            "Translation:",
            style
        )
    )


    content.append(
        Paragraph(
            translation.replace("\n","<br/>"),
            style
        )
    )

    doc.build(content)


    return send_file(
        pdf_path,
        as_attachment=True
    )
@socketio.on('join_room')
def handle_join(data):

    room = data['room']
    username = data['username']

    print("JOIN REQUEST:", room, username)

    join_room(room)

    user_sessions[request.sid] = {
        "room": room,
        "username": username
    }

    if room not in rooms:
        rooms[room] = []

    if username not in rooms[room]:
        rooms[room].append(username)

    print("ROOM USERS:", rooms[room])

    emit(
        "room_users",
        {
            "users": rooms[room]
        },
        room=room
    )
@socketio.on("active_speaker")
def active_speaker(data):

    emit(
        "speaker_changed",
        {
            "username": data["username"]
        },
        room=data["room"]
    )

@socketio.on("disconnect")
def handle_disconnect():

    sid = request.sid

    if sid in user_sessions:

        room = user_sessions[sid]["room"]
        username = user_sessions[sid]["username"]

        if room in rooms and username in rooms[room]:
            rooms[room].remove(username)

        emit(
            "room_users",
            {
                "users": rooms[room]
            },
            room=room
        )

        del user_sessions[sid]

@socketio.on('audio_chunk')
def handle_audio(data):

    room = data['room']
    username = data['username']
    audio_data = data['audio']

    emit(
        'receive_audio',
        {
            'username': username,
            'audio': audio_data
        },
        room=room,
        include_self=False
    )
    




# ---------------- MAIN ---------------- #
if __name__ == "__main__":

    socketio.run(
        app,
        debug=True,
        use_reloader=True,
        allow_unsafe_werkzeug=True
    )



    
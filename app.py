import os
import numpy as np
import traceback
import sqlite3

from flask import Flask, render_template, request, jsonify
from werkzeug.utils import secure_filename

# =========================
# ENV SAFETY
# =========================
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"

# =========================
# AUDIO LIBRARIES
# =========================
import librosa
import soundfile as sf
import resampy

# =========================
# IMAGE MODEL (PYTORCH)
# =========================
import torch
import torch.nn as nn
import torchvision.transforms as transforms
from torchvision import models
from PIL import Image

# =========================
# AUDIO MODEL (KERAS)
# =========================
from tensorflow.keras.models import load_model

# =========================
# FLASK CONFIG
# =========================
app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = "static/uploads"
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# =========================
# DATABASE CONFIG
# =========================
DB_NAME = "meowmood.db"

def init_db():
    try:
        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    message TEXT NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()
        print("✅ Database initialized")
    except Exception as e:
        print("❌ Database Init Error:", e)

# =========================
# MODEL PATHS
# =========================
BASE_DIR = r"C:\Users\nages\Documents\Internship\Infosys Springboard Intern\Cat_Emotion_Project\models"

FACE_MODEL_PATH = os.path.join(BASE_DIR, "cnn_cat_emotion_mobilenetv2_7classes.pth")
AUDIO_MODEL_PATH = os.path.join(BASE_DIR, "lstm_audio_emotion_10classes_final.h5")

# =========================
# LABELS
# =========================
IMAGE_EMOTIONS = [
    "Angry", "Disgusted", "Happy", "Normal",
    "Sad", "Scared", "Surprised"
]

AUDIO_EMOTIONS = [
    "Angry", "Defense", "Fighting", "Happy",
    "HuntingMind", "Mating", "MotherCall",
    "Paining", "Resting", "Warning"
]

# =========================
# LOAD MODELS
# =========================
print("⏳ Loading models...")

# ---- Audio Model ----
audio_model = None
try:
    if os.path.exists(AUDIO_MODEL_PATH):
        audio_model = load_model(AUDIO_MODEL_PATH)
        audio_model.predict(np.zeros((1, 1, 40)))  # warm-up
        print("✅ Audio model loaded")
    else:
        print("❌ Audio model file missing")
except Exception as e:
    print("❌ Audio model load error:", e)

# ---- Image Model ----
face_model = None
try:
    if os.path.exists(FACE_MODEL_PATH):
        state_dict = torch.load(FACE_MODEL_PATH, map_location=DEVICE)
        num_classes = (
            state_dict["classifier.1.weight"].shape[0]
            if "classifier.1.weight" in state_dict
            else len(IMAGE_EMOTIONS)
        )

        face_model = models.mobilenet_v2(weights=None)
        face_model.classifier[1] = nn.Linear(
            face_model.last_channel, num_classes
        )
        face_model.load_state_dict(state_dict, strict=False)
        face_model.to(DEVICE)
        face_model.eval()
        print("✅ Image model loaded")
    else:
        print("❌ Image model file missing")
except Exception as e:
    print("❌ Image model load error:", e)
    traceback.print_exc()

# =========================
# PREPROCESSING
# =========================
def preprocess_image(filepath):
    image = Image.open(filepath).convert("RGB")
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485, 0.456, 0.406],
            std=[0.229, 0.224, 0.225]
        )
    ])
    return transform(image).unsqueeze(0).to(DEVICE)

def preprocess_audio_fixed(filepath):
    """
    Stable audio preprocessing for LSTM.
    Matches training pipeline.
    Works for WAV + MP3.
    """
    try:
        y, sr = librosa.load(
            filepath,
            sr=22050,
            mono=True,
            duration=3.0,   # FIXED duration
            offset=0.5      # skip initial silence
        )
    except Exception as e:
        raise RuntimeError(f"Audio load failed: {e}")

    expected_len = int(sr * 3.0)
    if len(y) < expected_len:
        y = np.pad(y, (0, expected_len - len(y)))

    mfcc = librosa.feature.mfcc(
        y=y,
        sr=sr,
        n_mfcc=40
    )

    mfcc_mean = np.mean(mfcc.T, axis=0)
    return mfcc_mean.reshape(1, 1, 40)

# =========================
# ROUTES (PAGES)
# =========================
@app.route("/")
def home():
    return render_template("home.html")

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/predict")
def predict():
    return render_template("predict.html")

@app.route("/blog")
def blog():
    return render_template("blog.html")

@app.route("/contact")
def contact():
    return render_template("contact.html")

# =========================
# CONTACT FORM API
# =========================
@app.route("/submit_message", methods=["POST"])
def submit_message():
    try:
        data = request.get_json()
        name = data.get("name")
        email = data.get("email")
        message = data.get("message")

        if not name or not email or not message:
            return jsonify({"success": False, "error": "All fields are required"}), 400

        with sqlite3.connect(DB_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO messages (name, email, message) VALUES (?, ?, ?)",
                (name, email, message)
            )
            conn.commit()

        print(f"📩 Message saved from {name}")
        return jsonify({"success": True})

    except Exception as e:
        print("❌ Database Error:", e)
        return jsonify({"success": False, "error": str(e)}), 500

# =========================
# ANALYZE API
# =========================
@app.route("/analyze", methods=["POST"])
def analyze():
    try:
        if "file" not in request.files:
            return jsonify({"error": "No file uploaded"}), 400

        file = request.files["file"]
        if file.filename == "":
            return jsonify({"error": "No file selected"}), 400

        filename = secure_filename(file.filename)
        path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(path)

        name_lower = filename.lower()
        result, conf = "Unknown", 0

        # IMAGE
        if name_lower.endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp")):
            tensor = preprocess_image(path)
            with torch.no_grad():
                outputs = face_model(tensor)
                probs = torch.softmax(outputs[0], dim=0)
                idx = torch.argmax(probs).item()
                conf = round(probs[idx].item() * 100, 2)
                result = IMAGE_EMOTIONS[idx]

        # AUDIO
        elif name_lower.endswith((".wav", ".mp3")):
            data = preprocess_audio_fixed(path)
            preds = audio_model.predict(data)
            idx = int(np.argmax(preds[0]))
            conf = round(float(preds[0][idx]) * 100, 2)
            result = AUDIO_EMOTIONS[idx]

        else:
            return jsonify({"error": "Unsupported file format"}), 400

        if os.path.exists(path):
            os.remove(path)

        return jsonify({
            "emotion": result,
            "confidence": conf
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

# =========================
# RUN SERVER
# =========================
if __name__ == "__main__":
    init_db()
    app.run(debug=False)

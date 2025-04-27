from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
import cv2
import mediapipe as mp
import numpy as np
import math
import base64
from io import BytesIO
from PIL import Image
import uvicorn
from pydantic import BaseModel
from typing import Dict, Any, Optional
import time

app = FastAPI()

# Add CORS middleware to allow requests from the React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize MediaPipe FaceMesh with optimized settings for real-time
mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(
    refine_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5,
    max_num_faces=1  # Optimize by only detecting one face
)

# 3D model points (approximate) - from camera.py
model_points = np.array([
    (0.0, 0.0, 0.0),          # Nose tip
    (0.0, -330.0, -65.0),     # Chin
    (-225.0, 170.0, -135.0),  # Left eye left corner
    (225.0, 170.0, -135.0),   # Right eye right corner
    (-150.0, -150.0, -125.0), # Left mouth corner
    (150.0, -150.0, -125.0)   # Right mouth corner
])

# Convert rotation matrix to Euler angles - from camera.py
def rotation_matrix_to_euler_angles(R):
    sy = math.sqrt(R[0,0] * R[0,0] +  R[1,0] * R[1,0])
    singular = sy < 1e-6

    if not singular:
        x = math.atan2(R[2,1], R[2,2])
        y = math.atan2(-R[2,0], sy)
        z = math.atan2(R[1,0], R[0,0])
    else:
        x = math.atan2(-R[1,2], R[1,1])
        y = math.atan2(-R[2,0], sy)
        z = 0

    return np.array([math.degrees(x), math.degrees(y), math.degrees(z)])

# Smoothing factors - from camera.py
yaw_smooth, pitch_smooth = 0, 0
alpha = 0.6  # Smoothing factor

# Performance tracking
last_processing_time = 0
processing_times = []

# Model for receiving base64 encoded images
class ImageData(BaseModel):
    image_data: str

@app.post("/process-frame/")
async def process_frame(data: ImageData) -> Dict[str, Any]:
    """
    Process a single video frame and return attention metrics
    """
    global last_processing_time, processing_times
    
    start_time = time.time()
    
    try:
        # Split the base64 data
        image_data_parts = data.image_data.split(',')
        if len(image_data_parts) > 1:
            # Remove the data URL prefix
            image_data_base64 = image_data_parts[1]
        else:
            image_data_base64 = image_data_parts[0]
        
        # Decode base64 image
        image_data = base64.b64decode(image_data_base64)
        image = Image.open(BytesIO(image_data))
        
        # Resize image for faster processing if needed
        width, height = image.size
        if width > 640:  # Limit processing size for performance
            scale_factor = 640 / width
            new_width = 640
            new_height = int(height * scale_factor)
            image = image.resize((new_width, new_height), Image.LANCZOS)
        
        frame = np.array(image)
        
        # Convert the BGR image to RGB
        if len(frame.shape) == 3 and frame.shape[2] == 3:  # Check if the image has 3 channels
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        else:
            rgb_frame = frame
            
        attention_metrics = analyze_attention(rgb_frame)
        
        # Track processing time
        end_time = time.time()
        processing_time = end_time - start_time
        processing_times.append(processing_time)
        
        # Keep only the last 10 times
        if len(processing_times) > 10:
            processing_times.pop(0)
        
        # Calculate average processing time
        avg_time = sum(processing_times) / len(processing_times)
        
        attention_metrics["processing_time_ms"] = round(processing_time * 1000)
        attention_metrics["avg_processing_time_ms"] = round(avg_time * 1000)
        
        return attention_metrics
    except Exception as e:
        end_time = time.time()
        return {
            "error": str(e), 
            "success": False,
            "processing_time_ms": round((end_time - start_time) * 1000)
        }

def analyze_attention(rgb_frame) -> Dict[str, Any]:
    """
    Analyze attention based on face landmarks
    Adapted from the main loop in camera.py
    """
    global yaw_smooth, pitch_smooth
    
    results = face_mesh.process(rgb_frame)
    metrics = {
        "success": False,
        "attention_score": 0,
        "gaze_score": 0,
        "head_score": 0,
        "yaw": 0,
        "pitch": 0,
        "face_detected": False
    }
    
    if not results.multi_face_landmarks:
        return metrics
    
    metrics["face_detected"] = True
    landmarks = results.multi_face_landmarks[0].landmark
    
    # Extract iris landmarks (indices 468 for left iris center, 473 for right)
    left_iris = landmarks[468]
    right_iris = landmarks[473]

    # Get eye corners
    left_eye_left = landmarks[33]
    left_eye_right = landmarks[133]
    right_eye_left = landmarks[362]
    right_eye_right = landmarks[263]

    # Calculate gaze ratios
    left_eye_width = left_eye_right.x - left_eye_left.x
    left_iris_x = left_iris.x - left_eye_left.x
    left_ratio = left_iris_x / left_eye_width if left_eye_width != 0 else 0.5

    right_eye_width = right_eye_right.x - right_eye_left.x
    right_iris_x = right_iris.x - right_eye_left.x
    right_ratio = right_iris_x / right_eye_width if right_eye_width != 0 else 0.5

    avg_gaze_ratio = (left_ratio + right_ratio) / 2

    # Head pose estimation
    height, width = rgb_frame.shape[:2]
    image_points = np.array([
        (landmarks[4].x * width, landmarks[4].y * height),
        (landmarks[152].x * width, landmarks[152].y * height),
        (landmarks[33].x * width, landmarks[33].y * height),
        (landmarks[263].x * width, landmarks[263].y * height),
        (landmarks[61].x * width, landmarks[61].y * height),
        (landmarks[291].x * width, landmarks[291].y * height)
    ], dtype="double")

    focal_length = width
    center = (width/2, height/2)
    camera_matrix = np.array([
        [focal_length, 0, center[0]],
        [0, focal_length, center[1]],
        [0, 0, 1]
    ], dtype="double")

    dist_coeffs = np.zeros((4,1))

    success, rotation_vector, translation_vector = cv2.solvePnP(
        model_points, image_points, camera_matrix, dist_coeffs, flags=cv2.SOLVEPNP_ITERATIVE
    )

    if success:
        R, _ = cv2.Rodrigues(rotation_vector)
        angles = rotation_matrix_to_euler_angles(R)
        yaw, pitch, _ = angles

        # Exponential smoothing
        yaw_smooth = alpha * yaw + (1 - alpha) * yaw_smooth
        pitch_smooth = alpha * pitch + (1 - alpha) * pitch_smooth

        # Adjust thresholds
        head_yaw_threshold = 30
        head_pitch_threshold = 25

        yaw_score = max(0, 1 - abs(yaw_smooth) / head_yaw_threshold)
        pitch_score = max(0, 1 - abs(pitch_smooth) / head_pitch_threshold)
        head_score = (yaw_score + pitch_score) / 2 * 100

        # Gaze score adjustment
        gaze_threshold = 0.25  # Allow slight deviation
        gaze_diff = abs(avg_gaze_ratio - 0.5)
        gaze_score = max(0, 1 - gaze_diff / gaze_threshold) * 100

        # Weighted score balancing
        attention_score = 0.6 * head_score + 0.4 * gaze_score

        metrics.update({
            "success": True,
            "attention_score": round(attention_score),
            "gaze_score": round(gaze_score),
            "head_score": round(head_score),
            "yaw": round(yaw_smooth, 1),
            "pitch": round(pitch_smooth, 1),
        })
    
    return metrics

@app.get("/")
async def root():
    return {"message": "Attention Analysis API is running", "version": "1.1"}

if __name__ == "__main__":
    print("Starting Attention Analysis API server...")
    print("Access the API documentation at http://localhost:8000/docs")
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
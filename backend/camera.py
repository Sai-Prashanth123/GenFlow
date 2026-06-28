import cv2
import mediapipe as mp
import numpy as np
import math

# Initialize MediaPipe FaceMesh
mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(
    refine_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

# Camera setup
cap = cv2.VideoCapture(0)

# 3D model points (approximate)
model_points = np.array([
    (0.0, 0.0, 0.0),          # Nose tip
    (0.0, -330.0, -65.0),     # Chin
    (-225.0, 170.0, -135.0),  # Left eye left corner
    (225.0, 170.0, -135.0),   # Right eye right corner
    (-150.0, -150.0, -125.0), # Left mouth corner
    (150.0, -150.0, -125.0)   # Right mouth corner
])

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

# Smoothing factors
yaw_smooth, pitch_smooth = 0, 0
alpha = 0.6  # Smoothing factor

while cap.isOpened():
    success, frame = cap.read()
    if not success:
        break

    # Convert the BGR image to RGB
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = face_mesh.process(rgb_frame)

    if results.multi_face_landmarks:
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
        image_points = np.array([
            (landmarks[4].x * frame.shape[1], landmarks[4].y * frame.shape[0]),
            (landmarks[152].x * frame.shape[1], landmarks[152].y * frame.shape[0]),
            (landmarks[33].x * frame.shape[1], landmarks[33].y * frame.shape[0]),
            (landmarks[263].x * frame.shape[1], landmarks[263].y * frame.shape[0]),
            (landmarks[61].x * frame.shape[1], landmarks[61].y * frame.shape[0]),
            (landmarks[291].x * frame.shape[1], landmarks[291].y * frame.shape[0])
        ], dtype="double")

        focal_length = frame.shape[1]
        center = (frame.shape[1]/2, frame.shape[0]/2)
        camera_matrix = np.array([
            [focal_length, 0, center[0]],
            [0, focal_length, center[1]],
            [0, 0, 1]
        ], dtype="double")

        dist_coeffs = np.zeros((4,1))

        (success, rotation_vector, translation_vector) = cv2.solvePnP(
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

            # Display metrics
           # cv2.putText(frame, f"Head Yaw: {yaw_smooth:.1f}deg", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
           # cv2.putText(frame, f"Head Pitch: {pitch_smooth:.1f}deg", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, f"Gaze Score: {gaze_score:.1f}%", (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, f"Attention Score: {attention_score:.1f}%", (10, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    cv2.imshow('Attention Analyzer', frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
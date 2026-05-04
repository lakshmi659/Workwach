# WorkWatch: Monitoring of Employee Activity in Work From Home Environment

**MCA Final Year Project Report**
**Academic Year: 2024–2025**

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [Problem Statement](#2-problem-statement)
3. [Objectives](#3-objectives)
4. [System Architecture](#4-system-architecture)
5. [Technology Stack](#5-technology-stack)
6. [Module Descriptions](#6-module-descriptions)
7. [Key Algorithms and Concepts](#7-key-algorithms-and-concepts)
8. [Database Design](#8-database-design)
9. [System Flow Diagrams (Text Description)](#9-system-flow-diagrams-text-description)
10. [Privacy and Ethical Considerations](#10-privacy-and-ethical-considerations)
11. [How to Run the Project](#11-how-to-run-the-project)
12. [Conclusion](#12-conclusion)
13. [References](#13-references)

---

## 1. Introduction

The paradigm shift toward remote work, accelerated substantially by global health events in 2020–2022, has fundamentally altered how organisations manage their human capital. While remote work offers significant advantages including reduced commute time, improved work-life balance, and access to geographically distributed talent, it simultaneously introduces formidable challenges for employers seeking to assess employee productivity, engagement, and well-being without the benefit of physical proximity.

**WorkWatch** is a Python-based desktop application designed to address these challenges by implementing non-invasive behavioural and computer-based activity monitoring for employees operating in a Work From Home (WFH) environment. The system captures six distinct categories of activity data — user registration, login, mouse movements, keyboard activity, iris and eye movement, and dizziness/fatigue detection — and consolidates them into a unified real-time monitoring dashboard.

Unlike commercially available surveillance products that often blur the line between monitoring and invasion of privacy, WorkWatch is designed with a privacy-first philosophy: it does not capture screenshots, record audio, or log actual keystrokes. Instead, it derives aggregate behavioural metrics that indicate engagement levels without exposing sensitive personal content.

---

## 2. Problem Statement

The rapid and widespread adoption of remote work arrangements has created a measurable productivity monitoring gap for organisations. Traditional productivity metrics relied upon by management — such as physical presence at a workstation, observable task completion, and direct communication — are substantially diminished in a WFH context. Employers face the following specific challenges:

- **Activity verification**: It is difficult to ascertain whether a remote employee is genuinely engaged with work-related tasks during designated working hours, or whether the workstation is simply powered on while the employee is elsewhere.
- **Health and fatigue monitoring**: Prolonged screen work without adequate breaks is a well-documented occupational health risk, contributing to eye strain, musculoskeletal disorders, and cognitive fatigue. Supervisors who are physically co-located can observe signs of fatigue; remote managers cannot.
- **Data-driven HR decisions**: Without quantitative activity data, HR departments must rely on subjective self-reporting for assessments of effort and productivity.

WorkWatch addresses all three challenges through continuous, automated, and privacy-respecting monitoring.

---

## 3. Objectives

The specific objectives of the WorkWatch system are as follows:

1. To design and implement a secure user registration and authentication system using bcrypt password hashing.
2. To monitor and record mouse movement trajectories, click events, and scroll events throughout a work session.
3. To monitor keyboard activity at the category level (without logging actual characters) and compute rolling keystrokes-per-minute (KPM) metrics.
4. To implement real-time iris and eye movement detection using the device webcam and the Google MediaPipe FaceMesh model.
5. To detect signs of employee drowsiness and dizziness by computing the PERCLOS metric, monitoring head tilt angles, and detecting prolonged staring episodes.
6. To persist all collected metrics to a relational database (SQLite) with well-normalised schema design.
7. To present all metrics in a clean, real-time monitoring dashboard with alert notifications.

---

## 4. System Architecture

WorkWatch follows a modular, layered architecture pattern. The codebase is organised into five functional packages, each with clearly defined responsibilities:

```
workwatch/
│
├── main.py                  ← Application entry point and controller
├── config.py                ← Centralised configuration constants
├── requirements.txt         ← Python dependency manifest
│
├── auth/
│   ├── register.py          ← User registration GUI and logic
│   └── login.py             ← User authentication GUI and logic
│
├── database/
│   └── db_manager.py        ← All SQLite interactions (DAO layer)
│
├── tracking/
│   ├── mouse_tracker.py     ← pynput-based mouse event capture
│   ├── keyboard_tracker.py  ← pynput-based keyboard event capture
│   ├── eye_tracker.py       ← MediaPipe FaceMesh eye/iris detection
│   └── dizziness_detector.py← PERCLOS, head tilt, stare detection
│
├── dashboard/
│   └── dashboard.py         ← Real-time monitoring dashboard (Tkinter)
│
├── data/
│   └── workwatch.db         ← SQLite database (auto-created)
│
└── logs/
    └── workwatch.log        ← Application log file (auto-created)
```

**Architectural layers:**

| Layer | Packages | Responsibility |
|---|---|---|
| Presentation | `auth/`, `dashboard/` | Tkinter GUIs, user interaction |
| Business Logic | `tracking/` | Metric computation, alerting |
| Data Access | `database/` | SQL queries, ORM-like helpers |
| Configuration | `config.py` | Tunable thresholds and constants |

---

## 5. Technology Stack

| Component | Technology | Justification |
|---|---|---|
| Programming Language | Python 3.11+ | Rich ecosystem, rapid development, strong CV support |
| GUI Framework | Tkinter (stdlib) | Cross-platform, no additional installation |
| Input Monitoring | pynput 1.7.7 | Cross-platform mouse and keyboard hooks |
| Password Hashing | bcrypt 4.1.2 | Industry-standard adaptive hashing |
| Computer Vision | OpenCV 4.9 | Webcam capture, frame pre-processing |
| Facial Landmarks | MediaPipe 0.10 | 468-point FaceMesh with iris landmarks |
| Numerical Computing | NumPy 1.26 | Geometry computations, array operations |
| Database | SQLite 3 (stdlib) | Zero-configuration, file-based, sufficient for single-node deployment |

---

## 6. Module Descriptions

### 6.1 `config.py` — Central Configuration

All tunable parameters are defined as module-level constants in `config.py`. This design decision ensures that thresholds and paths can be adjusted without modifying business logic files. Key parameters include:

- `EAR_BLINK_THRESHOLD = 0.22` — the Eye Aspect Ratio value below which an eye is considered closed.
- `PERCLOS_THRESHOLD = 0.80` — the fraction of closed-eye frames in a 60-second window that triggers a drowsiness alert.
- `HEAD_TILT_ANGLE_THRESHOLD = 20.0` — the roll angle (in degrees) beyond which a head-drooping alert is triggered.
- `STARE_DURATION_THRESHOLD = 8.0` — seconds without a blink that triggers a staring/glazed-eyes alert.

### 6.2 `database/db_manager.py` — Data Access Object

The database manager follows the Data Access Object (DAO) pattern, providing clean, parameterised SQL methods for every data operation. Key design decisions include:

- **WAL journal mode**: Write-Ahead Logging is enabled to allow concurrent readers even while a write is in progress, which is important because multiple tracker threads write simultaneously.
- **Foreign keys**: Referential integrity is enforced at the SQLite level.
- **`sqlite3.Row` factory**: All query results are returned as dict-like `Row` objects, making column access by name both readable and maintainable.
- **Parameterised queries**: All SQL statements use `?` placeholders rather than string formatting, providing complete protection against SQL injection attacks.

### 6.3 `auth/register.py` — User Registration

The registration module validates six fields prior to database insertion:

1. Full name (non-empty)
2. Username (minimum 3 characters, unique in database)
3. Email (regex validation, unique in database)
4. Department (optional)
5. Password (minimum 6 characters, configurable)
6. Confirm Password (must match)

Passwords are processed with `bcrypt.gensalt(rounds=12)` before hashing, ensuring that even if the database is compromised, password recovery is computationally infeasible through brute-force attack.

### 6.4 `auth/login.py` — User Authentication

Login uses `bcrypt.checkpw()` to compare the submitted plain-text password against the stored hash without ever decrypting the stored value. A consecutive-failure counter limits login attempts to five before temporarily disabling the submit button, providing basic protection against credential stuffing attacks.

### 6.5 `tracking/mouse_tracker.py` — Mouse Tracking

The mouse tracker employs a two-thread architecture:

- **Listener thread** (pynput): fires on every mouse event (move, click, scroll) and updates shared in-memory state under a threading lock.
- **Sampler thread**: wakes every `MOUSE_SAMPLE_INTERVAL` seconds, computes the Euclidean displacement from the last recorded position, and writes one database record if displacement exceeds `MOUSE_IDLE_THRESHOLD` pixels.

This design prevents the database from being flooded with millions of raw movement events (which would occur if every `on_move` callback wrote to SQLite directly) while still preserving enough granularity for meaningful activity analysis.

### 6.6 `tracking/keyboard_tracker.py` — Keyboard Monitoring

The keyboard tracker deliberately refrains from recording actual keystrokes. Only the key category is stored:

| Category | Examples |
|---|---|
| `alphanumeric` | a–z, 0–9 |
| `special` | Space, Enter, Backspace, Tab |
| `modifier` | Shift, Ctrl, Alt, Cmd |
| `function` | F1–F12, Arrow keys, Home, End |

A sliding-window deque maintains the timestamps of the most recent presses within the last `KPM_WINDOW_SECONDS` (60 s) for real-time KPM computation.

### 6.7 `tracking/eye_tracker.py` — Eye and Iris Detection

The eye tracker interfaces with MediaPipe FaceMesh (`refine_landmarks=True`), which returns 478 landmarks per face — 468 mesh points plus 10 iris ring points (five per eye, indexed 468–477).

**Eye Aspect Ratio (EAR)** is computed for both eyes per the formulation of Soukupová and Čech (2016):

```
EAR = (||P2−P6|| + ||P3−P5||) / (2 × ||P1−P4||)
```

where P1–P6 are the six eye-contour landmarks ordered clockwise from the outer corner. This ratio is approximately 0.25–0.35 when the eye is open and drops below 0.22 upon closure.

**Iris position** is estimated as the pixel centroid of the four iris-ring landmarks for each eye, then averaged and normalised to the range [0, 1] relative to the frame dimensions.

**Blink detection** uses a consecutive-frame counter: the counter increments for each frame in which the average EAR falls below the threshold, and a blink is registered only when the counter reaches `EAR_CONSEC_FRAMES` (3) or more, preventing false positives from momentary landmark jitter.

### 6.8 `tracking/dizziness_detector.py` — Dizziness and Fatigue Detection

Three complementary algorithms run concurrently:

**PERCLOS (PERcentage CLOSure):** A rolling deque maintains `(timestamp, is_closed)` pairs for the past 60 seconds. PERCLOS is defined as:

```
PERCLOS = (frames with EAR < threshold) / (total frames in window)
```

A PERCLOS value exceeding 0.80 triggers a `HIGH` severity alert.

**Head Tilt (Roll Angle):** The roll angle of the head is estimated from the nose-tip (landmark 1) and chin (landmark 152) using:

```python
angle = math.degrees(math.atan2(dx, -dy))
```

where `(dx, dy)` is the vector from chin to nose. A persistent roll exceeding 20° indicates drooping associated with micro-sleep.

**Prolonged Staring:** The elapsed time since the last registered blink is tracked. Exceeding `STARE_DURATION_THRESHOLD` (8 seconds) triggers a `LOW` or `MEDIUM` severity alert, as sustained staring without blinking is a recognised indicator of reduced attention or glazed-eye fatigue.

All alerts include a configurable cooldown period (30 seconds per alert type) to prevent alert fatigue in the dashboard UI.

### 6.9 `dashboard/dashboard.py` — Real-Time Dashboard

The dashboard aggregates all tracker metrics into a card-based layout refreshed every second via `root.after(1000, callback)`. Key UI components include:

- **MetricCard**: A reusable Tkinter `Frame` subclass displaying a title, value, and unit in a visually distinct tile.
- **AlertBanner**: A collapsible red banner that appears when a dizziness alert fires and auto-dismisses after 8 seconds.
- **Session History**: A `ttk.Treeview` widget displaying the five most recent sessions with aggregated statistics.

Thread safety is maintained by using `root.after(0, callback)` to schedule UI updates on the main Tkinter thread when callbacks originate from background tracking threads.

---

## 7. Key Algorithms and Concepts

### 7.1 Eye Aspect Ratio (EAR) Computation

The EAR algorithm was originally proposed by Soukupová and Čech in their seminal paper *"Real-Time Eye Blink Detection Using Facial Landmarks"* (2016). The key insight is that the ratio of the vertical eye opening to the horizontal eye width remains relatively constant when the eye is open but collapses to near zero when the eye is closed.

Given six landmark points per eye in the order: outer corner (P1), two upper-lid points (P2, P3), inner corner (P4), two lower-lid points (P5, P6):

```
Vertical spread:  V1 = ||P2 - P6||
                  V2 = ||P3 - P5||
Horizontal span:  H  = ||P1 - P4||

EAR = (V1 + V2) / (2H)
```

This computation is performed separately for the left and right eye, and the arithmetic mean is used as the aggregate eye state metric.

### 7.2 PERCLOS Drowsiness Detection

PERCLOS is a scientifically validated measure of drowsiness first described by Wierwille and Ellsworth (1994) and later formally standardised. It measures the proportion of time within a defined epoch (typically 60 seconds) during which the eyes are at least 80% closed.

In WorkWatch, PERCLOS is approximated by the fraction of video frames within the rolling window in which the average EAR is below the blink threshold. This is a computationally efficient proxy for the true PERCLOS definition, appropriate for a real-time embedded application.

### 7.3 bcrypt Password Hashing

bcrypt is an adaptive hashing function designed specifically for password storage. Its key properties are:

- **Salt generation**: Each invocation generates a unique 128-bit random salt, ensuring that two users with identical passwords produce different hash values.
- **Cost factor**: The `rounds` parameter (12 in WorkWatch) controls the number of iterations. Increasing rounds by 1 doubles the computation time, allowing the algorithm to remain resistant to brute-force as hardware improves.
- **No decryption path**: bcrypt is a one-way function; verification is performed by hashing the candidate password with the stored salt and comparing the result.

---

## 8. Database Design

The SQLite database consists of five tables with the following entity-relationship structure:

```
users (1) ──────────────── (N) sessions
  │                              │
  │                    ┌─────────┴──────────┐
  │                    │                    │
  └──(N) mouse_events  └──(N) eye_events    │
  │                                         │
  └──(N) keyboard_events                    │
  │                                         │
  └──(N) dizziness_alerts ─────────────────┘
```

**Table: `users`**

| Column | Type | Description |
|---|---|---|
| user_id | INTEGER PK | Auto-incremented identifier |
| username | TEXT UNIQUE | Login handle |
| email | TEXT UNIQUE | Unique email address |
| password_hash | TEXT | bcrypt hash of password |
| full_name | TEXT | Display name |
| department | TEXT | Organisational unit |
| created_at | TEXT | ISO-8601 timestamp |
| is_active | INTEGER | Soft-delete flag |

**Table: `sessions`**

| Column | Type | Description |
|---|---|---|
| session_id | INTEGER PK | Auto-incremented |
| user_id | INTEGER FK | References `users` |
| login_time | TEXT | Session start timestamp |
| logout_time | TEXT | Session end timestamp (nullable) |
| duration_seconds | INTEGER | Computed on logout |

**Tables: `mouse_events`, `keyboard_events`, `eye_events`, `dizziness_alerts`** each carry `user_id` and `session_id` foreign keys, a precise timestamp, and domain-specific measurement columns as described in Section 6.

---

## 9. System Flow Diagrams (Text Description)

### 9.1 Application Navigation Flow

```
Application Start
      │
      ▼
Initialize Database (create tables if not exist)
      │
      ▼
┌─── Login Window ──────────────────────────────────┐
│  [Enter Username + Password]                       │
│         │                                          │
│  ┌──────┴──────────┐                              │
│  │  Credentials     │                              │
│  │  valid?          │                              │
│  │  (bcrypt check)  │                              │
│  └──────┬──────────┘                              │
│         │ YES                                      │
│         ▼                                          │
│  Start Session in DB  ──────────────────────────▶ │
│         │                                          │
│         ▼                                    [Register Link]
│  Open Dashboard ◀───────────────────────────────  │
└───────────────────────────────────────────────────┘
      │                          │
      │                    Register Window
      │                    [Enter details]
      │                          │
      │                    Validate + Hash
      │                          │
      │                    Insert user to DB
      │                          │
      └────────────────── Back to Login

Dashboard:
  ├── Start MouseTracker (thread)
  ├── Start KeyboardTracker (thread)
  ├── Start EyeTracker (thread)
  ├── Start DizzinessDetector (thread)
  ├── Refresh metrics every 1 second
  └── [Logout] → Stop trackers → End session → Login
```

### 9.2 Eye Tracking Processing Pipeline

```
Webcam Frame Capture (OpenCV)
      │
      ▼
BGR → RGB Conversion
      │
      ▼
MediaPipe FaceMesh.process(frame)
      │
      ├──── Face detected?
      │          │ YES
      │          ▼
      │    Extract 478 landmarks
      │          │
      │    ┌─────┴──────────────────────────┐
      │    │                                │
      │    ▼                                ▼
      │  Compute EAR (L + R)         Compute Iris Centre
      │    │                                │
      │    ▼                                ▼
      │  EAR < threshold?            Normalise to [0,1]
      │    │ YES → increment          (iris_x, iris_y)
      │    │       blink_counter
      │    │ NO  → counter ≥ 3?
      │    │         │ YES → register blink
      │    │         │       reset counter
      │    │
      │    ▼
      │  log_eye_event(DB)
      │
      └──── No face → skip frame
```

### 9.3 Dizziness Detection Flow

```
DizzinessDetector Loop (every frame):
      │
      ├── Read EAR from EyeTracker
      │         │
      │         ▼
      │   Append (timestamp, is_closed) to PERCLOS deque
      │   Prune entries older than 60s
      │   Compute PERCLOS = closed_frames / total_frames
      │         │
      │         ▼
      │   PERCLOS ≥ 0.80? ──YES──▶ fire_alert("PERCLOS", "HIGH/MEDIUM")
      │
      ├── Process MediaPipe FaceMesh for head-pose
      │         │
      │         ▼
      │   Compute roll angle (atan2 of nose-chin vector)
      │         │
      │         ▼
      │   |angle| ≥ 20°? ──YES──▶ fire_alert("HEAD_TILT", severity)
      │
      └── Check seconds_since_blink
                │
                ▼
          ≥ 8 seconds? ──YES──▶ fire_alert("STARE", "LOW/MEDIUM")

fire_alert():
  Check cooldown (30s per type)
  log_dizziness_alert(DB)
  invoke alert_callback() → Dashboard.show_banner()
```

---

## 10. Privacy and Ethical Considerations

WorkWatch has been designed with explicit safeguards to balance organisational monitoring requirements against individual employee privacy rights:

**What WorkWatch does NOT collect:**
- Actual keystrokes (individual characters typed)
- Screenshots or screen recordings
- Website URLs or application names accessed
- Audio from the microphone
- Facial images or video recordings (the webcam is used for real-time analysis only; no frames are stored)

**What WorkWatch DOES collect:**
- Mouse movement distance and click/scroll counts (not trajectories)
- Keyboard activity by category and frequency
- Aggregated eye metrics (EAR, blink count, iris position)
- Behavioural anomalies (drowsiness/fatigue indicators)

**Recommended organisational practices:**
- Employees should be explicitly informed of monitoring and consent obtained.
- The WorkWatch database should be accessible only to authorised HR personnel.
- Monitoring data should be retained for no longer than the period necessary for its stated purpose, consistent with applicable data protection regulations (e.g., DPDP Act 2023 in India, GDPR in Europe).

---

## 11. How to Run the Project

### Prerequisites

- Python 3.11 or higher
- A system webcam (for eye tracking features)
- Operating system: Windows 10+, macOS 12+, or Ubuntu 20.04+

### Installation

```bash
# 1. Clone or extract the project directory
cd workwatch

# 2. (Recommended) Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Linux / macOS
venv\Scripts\activate.bat       # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch the application
python main.py
```

### First-time usage

1. The application opens the Login screen.
2. Click **"New employee? Register here"** to create an account.
3. Fill in Full Name, Username, Email, Department, and a password.
4. After successful registration, log in with the created credentials.
5. The monitoring dashboard will open and all trackers will start automatically.
6. To exit, click **Logout**; this terminates all trackers and records the session end time.

---

## 12. Conclusion

WorkWatch demonstrates that comprehensive employee activity monitoring in a WFH environment can be implemented in a modular, privacy-conscious, and technically rigorous manner using Python's rich ecosystem. The system successfully integrates five distinct tracking technologies — GUI-based authentication, input device monitoring, computer vision–based eye tracking, and physiological fatigue detection — into a cohesive real-time monitoring platform.

The use of MediaPipe FaceMesh for iris detection avoids the need for expensive depth cameras or proprietary hardware, making the system deployable on any standard workstation equipped with a webcam. The PERCLOS-based drowsiness detection implements a scientifically validated approach that is directly applicable to occupational health monitoring in corporate environments.

Future enhancements could include: integration with an employer-facing web dashboard for multi-employee aggregated reporting, machine learning–based anomaly detection for unusual activity patterns, and browser extension–based application usage tracking (with explicit employee consent).

---

## 13. References

1. Soukupová, T. and Čech, J. (2016). *Real-Time Eye Blink Detection Using Facial Landmarks*. 21st Computer Vision Winter Workshop (CVWW 2016), Rimske Toplice, Slovenia.

2. Wierwille, W.W. and Ellsworth, L.A. (1994). *Evaluation of driver drowsiness by trained raters*. Accident Analysis & Prevention, 26(5), pp.571–581.

3. Lugaresi, C. et al. (2019). *MediaPipe: A Framework for Building Perception Pipelines*. Workshop on Computer Vision for AR/VR at CVPR 2019.

4. Provos, N. and Mazières, D. (1999). *A Future-Adaptable Password Scheme*. Proceedings of the USENIX Annual Technical Conference, Freenix Track, pp.81–91.

5. Bradski, G. (2000). *The OpenCV Library*. Dr. Dobb's Journal of Software Tools.

6. Government of India (2023). *The Digital Personal Data Protection Act, 2023*. Ministry of Electronics and Information Technology.

7. Python Software Foundation (2024). *Python 3.11 Documentation*. Available at: https://docs.python.org/3.11/

8. pynput contributors (2024). *pynput – Monitor and control input devices*. Available at: https://pypi.org/project/pynput/

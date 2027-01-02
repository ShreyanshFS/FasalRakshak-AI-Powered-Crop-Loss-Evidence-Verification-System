# MACHINE LEARNING SPECIFICATION: FasalRakshak

## 1. Computer Vision Damage Classifier
* **Problem Type**: Multi-class image classification and severity estimation.
* **Target Classes**:
  - `Wheat_Healthy`, `Wheat_Submerged`, `Wheat_Lodged`
  - `Rice_Healthy`, `Rice_Inundated`, `Rice_Blight`
  - `Cotton_Healthy`, `Cotton_Defoliated`, `Cotton_Boll_Rot`
* **Model Backbone**: MobileNetV3 / ResNet-50 fine-tuned on crop loss datasets.
* **Input Resolution**: 224x224 RGB images.

---

## 2. Image Quality & Perceptual Hashing Engine
* **Blur Assessment**: OpenCV Laplacian variance. Threshold $V < 80.0$ flagged as blurred.
* **Perceptual Hash (`pHash`)**: Computes 64-bit DCT hash for invariant image similarity lookup.
* **Similarity Vector Search**: Nearest-neighbor search in PostgreSQL `pgvector` table storing perceptual embeddings. Hamming distance $\le 4$ flagged as duplicate image reuse.

---

## 3. Composite Confidence Scoring Formula
$$\text{Confidence Score} = 0.25 \times Q + 0.35 \times V + 0.25 \times W + 0.15 \times A$$

While no trained damage model is configured (`CV_WEIGHTS_PATH` is empty) there is no $V$, and the other three are scaled up to 100%: $(0.25Q + 0.25W + 0.15A) / 0.65$.

Where:
* $Q$: Quality Score (0–100) based on image blur and exposure.
* $V$: Computer Vision Damage Classification Confidence (0–100).
* $W$: Weather Event Correlation Score (0–100) comparing rainfall/wind against reported loss date.
* $A$: Integrity Score (100 if clean, 0 if duplicate/spoofed flag).

---

## 4. AI Auto-Judgment Thresholds
The AI pipeline evaluates the composite confidence score and critical anomaly flags to make automated decisions:
* **Auto-Reject (`auto_rejected`)**: If any critical anomaly flag (e.g., duplicate image) is present, OR if the composite score is **< 45**.
* **Auto-Approve (`auto_approved`)**: If no critical flags exist AND the composite score is **≥ 75**.
* **Human Review (`under_review`)**: If no critical flags exist AND the composite score is between **45 and 74**, the claim is escalated to an official.

All auto-judged decisions are recorded in `case_history` by the "System" and remain fully overridable by officials.

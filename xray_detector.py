import cv2
import numpy as np
from datetime import datetime
import json

# Object-to-risk mapping (typical airport security items)
RISK_DATABASE = {
    # Illegal items (Risk: 90-100)
    "gun": {"risk": 95, "category": "illegal", "label": "🔴 Firearm Detected"},
    "pistol": {"risk": 95, "category": "illegal", "label": "🔴 Firearm Detected"},
    "rifle": {"risk": 95, "category": "illegal", "label": "🔴 Firearm Detected"},
    "knife": {"risk": 88, "category": "illegal", "label": "🔴 Large Knife"},
    "blade": {"risk": 85, "category": "illegal", "label": "🔴 Blade Weapon"},
    "bomb": {"risk": 100, "category": "illegal", "label": "🔴 Explosive Device"},
    "explosive": {"risk": 100, "category": "illegal", "label": "🔴 Explosive Material"},
    
    # Suspicious items (Risk: 40-70)
    "lighter": {"risk": 35, "category": "caution", "label": "🟡 Lighter"},
    "lighter_fuel": {"risk": 60, "category": "suspicious", "label": "🟡 Flammable Liquid"},
    "aerosol": {"risk": 50, "category": "suspicious", "label": "🟡 Aerosol Can"},
    "scissors": {"risk": 45, "category": "suspicious", "label": "🟡 Sharp Object"},
    "screwdriver": {"risk": 55, "category": "suspicious", "label": "🟡 Pointed Tool"},
    "hammer": {"risk": 50, "category": "suspicious", "label": "🟡 Heavy Tool"},
    "pliers": {"risk": 40, "category": "suspicious", "label": "🟡 Tool"},
    "liquid_bottle": {"risk": 65, "category": "suspicious", "label": "🟡 Liquid (500ml+)"},
    "battery": {"risk": 30, "category": "caution", "label": "🟡 Large Battery"},
    
    # Legal items (Risk: 0-20)
    "laptop": {"risk": 5, "category": "legal", "label": "🟢 Laptop"},
    "phone": {"risk": 2, "category": "legal", "label": "🟢 Mobile Phone"},
    "camera": {"risk": 5, "category": "legal", "label": "🟢 Camera"},
    "book": {"risk": 0, "category": "legal", "label": "🟢 Book"},
    "wallet": {"risk": 0, "category": "legal", "label": "🟢 Wallet"},
    "keys": {"risk": 2, "category": "legal", "label": "🟢 Keys"},
    "watch": {"risk": 0, "category": "legal", "label": "🟢 Watch"},
    "bag": {"risk": 0, "category": "legal", "label": "🟢 Bag"},
}

class XRayDetector:
    def __init__(self):
        self.colors = {
            "illegal": (0, 0, 255),      # Red
            "suspicious": (0, 165, 255),  # Orange
            "caution": (0, 255, 255),     # Yellow
            "legal": (0, 255, 0)          # Green
        }
    
    def detect_objects(self, image_path):
        """
        Simulate object detection on X-Ray image.
        In production, use YOLOv8 or similar model.
        """
        try:
            img = cv2.imread(image_path)
            if img is None:
                return None
            
            # Simulate detection results (in production: use actual YOLO model)
            detections = self._simulate_detections(img)
            
            # Draw bounding boxes on image
            annotated_img = self._draw_boxes(img.copy(), detections)
            
            # Save annotated image
            output_path = image_path.replace('.jpg', '_annotated.jpg').replace('.png', '_annotated.png')
            cv2.imwrite(output_path, annotated_img)
            
            return {
                "success": True,
                "detections": detections,
                "output_path": output_path,
                "timestamp": datetime.utcnow().isoformat()
            }
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _simulate_detections(self, img):
        """Simulate object detection results"""
        h, w = img.shape[:2]
        
        # Simulated detection examples (replace with actual YOLO predictions)
        simulated_objects = [
            {"name": "laptop", "x": 50, "y": 60, "w": 150, "h": 100, "confidence": 0.92},
            {"name": "knife", "x": 250, "y": 80, "w": 40, "h": 120, "confidence": 0.88},
            {"name": "phone", "x": 150, "y": 200, "w": 60, "h": 120, "confidence": 0.95},
            {"name": "lighter", "x": 400, "y": 150, "w": 30, "h": 50, "confidence": 0.75},
        ]
        
        detections = []
        for obj in simulated_objects:
            risk_info = RISK_DATABASE.get(obj["name"], {"risk": 25, "category": "caution", "label": "Unknown"})
            detections.append({
                "object_name": obj["name"],
                "bbox": [obj["x"], obj["y"], obj["w"], obj["h"]],
                "confidence": obj["confidence"],
                "risk_score": risk_info["risk"],
                "category": risk_info["category"],
                "label": risk_info["label"]
            })
        
        return detections
    
    def _draw_boxes(self, img, detections):
        """Draw bounding boxes with labels on image"""
        for det in detections:
            x, y, w, h = det["bbox"]
            x2, y2 = x + w, y + h
            
            color = self.colors.get(det["category"], (255, 255, 255))
            thickness = 3 if det["category"] == "illegal" else 2
            
            # Draw rectangle
            cv2.rectangle(img, (x, y), (x2, y2), color, thickness)
            
            # Draw label background
            label = f"{det['object_name']} ({det['risk_score']}%)"
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.5
            text_thickness = 1
            text_size = cv2.getTextSize(label, font, font_scale, text_thickness)[0]
            
            label_bg = [x, y - text_size[1] - 8, text_size[0] + 8, text_size[1] + 8]
            cv2.rectangle(img, (label_bg[0], label_bg[1]), (label_bg[0] + label_bg[2], label_bg[1] + label_bg[3]), color, -1)
            
            # Draw text
            cv2.putText(img, label, (x + 4, y - 4), font, font_scale, (255, 255, 255), text_thickness)
        
        return img
    
    def calculate_overall_risk(self, detections):
        """Calculate overall bag risk score"""
        if not detections:
            return 0
        
        # Highest individual risk + weighted average
        individual_risks = [d["risk_score"] for d in detections]
        max_risk = max(individual_risks) if individual_risks else 0
        avg_risk = sum(individual_risks) / len(individual_risks) if individual_risks else 0
        
        # Weighted: 60% max + 40% average
        overall_risk = (max_risk * 0.6) + (avg_risk * 0.4)
        return round(overall_risk, 2)
    
    def get_alert_level(self, risk_score):
        """Determine alert severity level"""
        if risk_score >= 80:
            return {
                "level": "HIGH",
                "emoji": "🔴",
                "color": "#ff0000",
                "sound": "alarm_high.mp3",
                "action": "BLOCK"
            }
        elif risk_score >= 50:
            return {
                "level": "MEDIUM",
                "emoji": "🟡",
                "color": "#ffaa00",
                "sound": "alarm_medium.mp3",
                "action": "INSPECT"
            }
        else:
            return {
                "level": "LOW",
                "emoji": "🟢",
                "color": "#00ff00",
                "sound": None,
                "action": "ALLOW"
            }
    
    def format_scan_result(self, scan_data, detections):
        """Format scan result for blockchain storage"""
        overall_risk = self.calculate_overall_risk(detections)
        alert_level = self.get_alert_level(overall_risk)
        
        return {
            "scan_id": scan_data.get("scan_id"),
            "timestamp": datetime.utcnow().isoformat(),
            "overall_risk": overall_risk,
            "alert_level": alert_level["level"],
            "detected_objects": len(detections),
            "items": [
                {
                    "name": d["object_name"],
                    "risk": d["risk_score"],
                    "category": d["category"],
                    "confidence": d["confidence"]
                }
                for d in detections
            ],
            "decision": alert_level["action"],
            "alert_emoji": alert_level["emoji"]
        }

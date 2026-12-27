class AlertSystem {
    constructor() {
        this.audioContext = null;
        this.alertQueue = [];
        this.isPlaying = false;
        this.setupSocket();
    }
    
    setupSocket() {
        try {
            const socket = io();
            socket.on('new_scan', (data) => {
                this.handleNewScan(data);
            });
        } catch (e) {
            console.log('Socket not available');
        }
    }
    
    handleNewScan(scanData) {
        // Visual alert
        this.showVisualAlert(scanData);
        
        // Audio alert based on risk level
        if (scanData.alert_level === 'HIGH') {
            this.playHighRiskAlarm();
        } else if (scanData.alert_level === 'MEDIUM') {
            this.playMediumRiskAlert();
        }
        
        // Push notification
        this.showNotification(scanData);
    }
    
    showVisualAlert(data) {
        const alertDiv = document.createElement('div');
        const bgColor = data.alert_level === 'HIGH' ? '#ff0000' : 
                       data.alert_level === 'MEDIUM' ? '#ffaa00' : '#00ff00';
        const textColor = data.alert_level === 'HIGH' ? '#ffcccc' : 
                         data.alert_level === 'MEDIUM' ? '#ffeecc' : '#ccffcc';
        
        alertDiv.style.cssText = `
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            background: ${bgColor}40;
            border-bottom: 4px solid ${bgColor};
            padding: 20px;
            color: ${textColor};
            font-size: 18px;
            font-weight: bold;
            text-align: center;
            z-index: 10000;
            animation: slideDown 0.3s ease;
            box-shadow: 0 10px 40px ${bgColor}60;
        `;
        
        alertDiv.innerHTML = `
            ${data.emoji} ${data.message}<br>
            <small>Scan: ${data.scan_id} | Bag: ${data.bag_id}</small>
        `;
        
        document.body.appendChild(alertDiv);
        setTimeout(() => alertDiv.style.opacity = '0', 3000);
        setTimeout(() => alertDiv.remove(), 3300);
    }
    
    playHighRiskAlarm() {
        this.playBeep(800, 500, 0.8);
        this.playBeep(1200, 500, 0.8);
        this.playBeep(800, 500, 0.8);
    }
    
    playMediumRiskAlert() {
        this.playBeep(600, 300, 0.6);
        this.playBeep(800, 300, 0.6);
    }
    
    playBeep(freq, duration, volume) {
        try {
            if (!this.audioContext) {
                this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
            }
            
            const ctx = this.audioContext;
            const oscillator = ctx.createOscillator();
            const gainNode = ctx.createGain();
            
            oscillator.connect(gainNode);
            gainNode.connect(ctx.destination);
            
            oscillator.frequency.value = freq;
            oscillator.type = 'sine';
            gainNode.gain.setValueAtTime(volume, ctx.currentTime);
            gainNode.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + duration / 1000);
            
            oscillator.start(ctx.currentTime);
            oscillator.stop(ctx.currentTime + duration / 1000);
        } catch (e) {
            console.log('Audio playback not available');
        }
    }
    
    showNotification(data) {
        if ('Notification' in window && Notification.permission === 'granted') {
            new Notification(data.emoji + ' ' + data.message, {
                body: `Bag: ${data.bag_id} | Risk: ${data.risk_score}/100`,
                icon: '/static/alert.png',
                tag: data.scan_id
            });
        }
    }
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    window.alertSystem = new AlertSystem();
    
    // Request notification permission
    if ('Notification' in window && Notification.permission === 'default') {
        Notification.requestPermission();
    }
});

// Add animation
const style = document.createElement('style');
style.textContent = `
    @keyframes slideDown {
        from { transform: translateY(-100%); opacity: 0; }
        to { transform: translateY(0); opacity: 1; }
    }
    @keyframes slideIn {
        from { transform: translateX(400px); opacity: 0; }
        to { transform: translateX(0); opacity: 1; }
    }
`;
document.head.appendChild(style);

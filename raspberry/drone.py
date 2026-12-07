# from flask import Flask, jsonify, request, send_from_directory
# from flask_cors import CORS
# from pymavlink import mavutil

# app = Flask(__name__, static_folder='site', static_url_path='')
# CORS(app)

# # Connexion au Pixhawk depuis le Raspberry Pi (ajuste le port si besoin, ex: /dev/ttyACM0)
# try:
#     master = mavutil.mavlink_connection('/dev/ttyACM0', baud=57600)
#     master.wait_heartbeat()
#     print("Connexion au Pixhawk établie avec succès !")
# except Exception as e:
#     print(f"Erreur de connexion au Pixhawk : {e}")
#     master = None

# @app.route('/api/drone', methods=['GET'])
# def get_real_telemetry():
#     lat, lon, alt, speed, battery = 49.848, 3.287, 0, 0, 100
    
#     if master:
#         # Demande et lecture des vraies données MAVLink du drone
#         msg = master.recv_match(type='GLOBAL_POSITION_INT', blocking=True, timeout=0.5)
#         if msg:
#             lat = msg.lat / 1e7
#             lon = msg.lon / 1e7
#             alt = msg.relative_alt / 1000.0
            
#         # Lecture de la batterie (SYS_STATUS)
#         bat_msg = master.recv_match(type='SYS_STATUS', blocking=False)
#         if bat_msg:
#             battery = bat_msg.battery_remaining / 10.0 # en pourcentage

#     drone_data = {
#         "status": "En vol" if alt > 1 else "Au sol",
#         "altitude": alt,
#         "speed": speed,
#         "battery": battery,
#         "step": 2 if alt > 1 else 0,
#         "position": {
#             "latitude": lat,
#             "longitude": lon
#         }
#     }

#     return jsonify({
#         "drone": drone_data,
#         "history": []
#     })

# @app.route('/api/drone/mission', methods=['POST'])
# def send_mission_to_drone():
#     data = request.json
#     target_lat = data.get('lat')
#     target_lng = data.get('lng')
    
#     if not master:
#         return jsonify({"success": False, "message": "Pixhawk non connecte"}), 500

#     # Ici, on enverra les commandes MAVLink de waypoint au Pixhawk pour de vrai
#     print(f"Envoi du waypoint au Pixhawk : {target_lat}, {target_lng}")
    
#     return jsonify({"success": True, "message": "Mission transmise au vrai drone !"})

# if __name__ == '__main__':
#     # Le serveur tourne sur le Raspberry Pi et écoute sur tout le réseau local
#     app.run(host='0.0.0.0', port=5000)

from datetime import datetime
import math
import time
import uuid
from flask import Flask, jsonify, request
from flask_cors import CORS
from pymavlink import mavutil

app = Flask(__name__, static_folder='site', static_url_path='')
CORS(app)

# --- CONFIGURATION ---
SIMULATION_MODE = True
MAVLINK_PORT = '/dev/ttyACM0'
MAVLINK_BAUD = 57600

START_COORDS = (49.848, 3.287)  # INSSET, Saint-Quentin

try:
    master = mavutil.mavlink_connection(MAVLINK_PORT, baud=MAVLINK_BAUD)
    master.wait_heartbeat(timeout=3)
    print("Connexion au Pixhawk établie avec succès !")
except Exception as e:
    print(f"Pixhawk non connecté (mode simulation actif) : {e}")
    master = None

state = {
    "active_mission": None,
    "history": [],
    "sim_start_time": None,
    "sim_mission_saved": False,
    "drone": {
        "status": "Au sol",
        "altitude": 0.0,
        "speed": 0.0,
        "battery": 100.0,
        "gps_sats": 0,
        "step": 0,  # 0: repos, 1: décollage, 2: en route, 3: livraison, 4: retour, 5: atterrissage
        "destination_name": None,
        "position": {
            "latitude": START_COORDS[0],
            "longitude": START_COORDS[1],
        },
        "order": None,
    },
}


def now_hm():
    return datetime.now().strftime("%H:%M")


def trigger_gripper_open():
    """
    Déclenche l'ouverture de la pince du drone pour lâcher le colis.
    À connecter au GPIO Raspberry Pi ou au servo Pixhawk en mode réel.
    """
    print("[PINCE] Ouverture de la pince -> colis lâché.")
    return True


def read_real_telemetry():
    lat, lon = state["drone"]["position"]["latitude"], state["drone"]["position"]["longitude"]
    alt = state["drone"]["altitude"]
    speed = state["drone"]["speed"]
    battery = state["drone"]["battery"]
    sats = state["drone"]["gps_sats"]

    if master:
        pos_msg = master.recv_match(type='GLOBAL_POSITION_INT', blocking=False)
        if pos_msg:
            lat = pos_msg.lat / 1e7
            lon = pos_msg.lon / 1e7
            alt = max(0.0, pos_msg.relative_alt / 1000.0)
            vx = pos_msg.vx / 100.0
            vy = pos_msg.vy / 100.0
            speed = math.hypot(vx, vy)

        bat_msg = master.recv_match(type='SYS_STATUS', blocking=False)
        if bat_msg and bat_msg.battery_remaining >= 0:
            battery = float(bat_msg.battery_remaining)

        gps_msg = master.recv_match(type='GPS_RAW_INT', blocking=False)
        if gps_msg:
            sats = int(gps_msg.satellites_visible)

    step = 2 if alt > 1.0 else 0
    status = "En vol" if alt > 1.0 else "Au sol"

    state["drone"].update({
        "status": status,
        "altitude": round(alt, 1),
        "speed": round(speed, 1),
        "battery": round(battery, 1),
        "gps_sats": sats,
        "step": step,
        "position": {"latitude": lat, "longitude": lon},
    })


def update_simulated_telemetry():
    mission = state["active_mission"]
    drone = state["drone"]

    if not mission or state["sim_start_time"] is None:
        drone["status"] = "Au sol"
        drone["altitude"] = 0.0
        drone["speed"] = 0.0
        drone["step"] = 0
        drone["position"] = {"latitude": START_COORDS[0], "longitude": START_COORDS[1]}
        return

    elapsed = time.time() - state["sim_start_time"]
    target_lat = mission["lat"]
    target_lng = mission["lng"]
    order = drone.get("order")
    delivered = bool(order and order.get("package_delivered"))

    drone["battery"] = max(15.0, round(100.0 - elapsed * 0.4, 1))
    drone["gps_sats"] = 14

    if elapsed < 4:
        drone["step"] = 1
        drone["status"] = "Décollage"
        drone["altitude"] = round((elapsed / 4.0) * 25.0, 1)
        drone["speed"] = 3.0
        drone["position"] = {"latitude": START_COORDS[0], "longitude": START_COORDS[1]}

    elif elapsed < 14:
        progress = (elapsed - 4.0) / 10.0
        drone["step"] = 2
        drone["status"] = "En route"
        drone["altitude"] = 25.0
        drone["speed"] = 12.0
        drone["position"] = {
            "latitude": START_COORDS[0] + (target_lat - START_COORDS[0]) * progress,
            "longitude": START_COORDS[1] + (target_lng - START_COORDS[1]) * progress,
        }

    elif not delivered:
        drone["step"] = 3
        drone["status"] = "Livraison (attente scan QR)"
        drone["altitude"] = 5.0
        drone["speed"] = 0.0
        drone["position"] = {"latitude": target_lat, "longitude": target_lng}

    else:
        delivered_ts = state.get("delivered_at") or time.time()
        since_delivery = time.time() - delivered_ts

        if since_delivery < 8:
            progress = min(1.0, since_delivery / 8.0)
            drone["step"] = 4
            drone["status"] = "Retour"
            drone["altitude"] = 25.0
            drone["speed"] = 12.0
            drone["position"] = {
                "latitude": target_lat + (START_COORDS[0] - target_lat) * progress,
                "longitude": target_lng + (START_COORDS[1] - target_lng) * progress,
            }

        elif since_delivery < 12:
            land_progress = min(1.0, (since_delivery - 8.0) / 4.0)
            drone["step"] = 5
            drone["status"] = "Atterrissage"
            drone["altitude"] = round(max(0.0, (1.0 - land_progress) * 25.0), 1)
            drone["speed"] = 2.0
            drone["position"] = {"latitude": START_COORDS[0], "longitude": START_COORDS[1]}

        else:
            drone["step"] = 5
            drone["status"] = "Au sol"
            drone["altitude"] = 0.0
            drone["speed"] = 0.0
            drone["position"] = {"latitude": START_COORDS[0], "longitude": START_COORDS[1]}

            if not state["sim_mission_saved"]:
                state["history"].insert(0, {
                    "id": len(state["history"]) + 1,
                    "time": now_hm(),
                    "destination": f"{mission['recipient']} — {mission['name']}",
                    "status": "Colis déposé (QR scanné)",
                })
                state["sim_mission_saved"] = True

@app.route('/api/drone/status', methods=['GET'])
def get_server_status():
    return jsonify({
        "ok": True,
        "simulation_mode": SIMULATION_MODE,
        "mavlink_connected": master is not None,
    })


@app.route('/api/drone', methods=['GET'])
def get_telemetry():
    if SIMULATION_MODE:
        update_simulated_telemetry()
    else:
        read_real_telemetry()

    return jsonify({
        "drone": state["drone"],
        "history": state["history"],
    })


@app.route('/api/drone/mission', methods=['POST'])
def create_mission():
    data = request.json or {}
    target_lat = data.get('lat')
    target_lng = data.get('lng')
    dest_name = data.get('name') or 'Destination Saint-Quentin'
    recipient = data.get('recipient') or 'Destinataire'
    package_type = data.get('package_type') or 'Colis standard'
    instructions = data.get('instructions') or ''

    if target_lat is None or target_lng is None:
        return jsonify({"success": False, "message": "Coordonnées lat/lng manquantes"}), 400

    order_id = f"COLIS-{uuid.uuid4().hex[:6].upper()}"
    qr_payload = f"DRONEDELIVER|{order_id}"
    dist_km = math.hypot(
        (float(target_lat) - START_COORDS[0]) * 111.0,
        (float(target_lng) - START_COORDS[1]) * 71.0,
    )
    flight_seconds = max(14, int((dist_km * 1000.0) / 12.0) + 6)
    eta_timestamp = time.time() + flight_seconds
    eta_clock = datetime.fromtimestamp(eta_timestamp).strftime("%H:%M:%S")
    state["active_mission"] = {
        "lat": float(target_lat),
        "lng": float(target_lng),
        "name": dest_name,
        "recipient": recipient,
        "package_type": package_type,
        "instructions": instructions,
    }
    state["sim_start_time"] = time.time()
    state["delivered_at"] = None
    state["sim_mission_saved"] = False

    state["drone"]["destination_name"] = dest_name
    state["drone"]["order"] = {
        "order_id": order_id,
        "package_type": package_type,
        "qr_payload": qr_payload,
        "qr_scanned": False,
        "gripper_open": False,
        "package_delivered": False,
        "recipient": recipient,
        "destination_name": dest_name,
        "target_lat": float(target_lat),
        "target_lng": float(target_lng),
        "eta_clock": eta_clock,
        "eta_timestamp": eta_timestamp,
    }

    if not SIMULATION_MODE:
        if not master:
            return jsonify({"success": False, "message": "Pixhawk non connecté"}), 500
        print(f"[MAVLINK] Mission préparée vers {target_lat}, {target_lng}")

    return jsonify({
        "success": True,
        "message": "Mission créée et QR code du colis généré.",
        "order": state["drone"]["order"],
    })


@app.route('/api/drone/scan', methods=['POST'])
def handle_qr_scan():
    """
    Endpoint appelé par l'application du client lorsqu'il scanne le QR code du colis.
    Peut recevoir {"qr_payload": "DRONEDELIVER|COLIS-XXXXXX", "auto_release": true}.
    """
    data = request.json or {}
    qr_payload = data.get('qr_payload')
    auto_release = bool(data.get('auto_release', True))
    order = state["drone"].get("order")

    if not order:
        return jsonify({"success": False, "message": "Aucune commande active"}), 400

    if qr_payload and qr_payload != order.get("qr_payload"):
        return jsonify({"success": False, "message": "QR code invalide pour cette commande"}), 400

    order["qr_scanned"] = True

    if auto_release and not order.get("package_delivered"):
        opened = trigger_gripper_open()
        order["gripper_open"] = opened
        order["package_delivered"] = opened
        state["delivered_at"] = time.time()

    return jsonify({
        "success": True,
        "message": "QR code scanné : pince ouverte, colis déposé, retour en cours.",
        "order": order,
    })


@app.route('/api/drone/release', methods=['POST'])
def release_package():
    """
    Ouverture manuelle de la pince (si tu veux déclencher l'ouverture séparément après le scan).
    """
    order = state["drone"].get("order")
    if not order:
        return jsonify({"success": False, "message": "Aucune commande active"}), 400

    if not order.get("qr_scanned"):
        return jsonify({
            "success": False,
            "message": "Le QR code du colis doit d'abord être scanné.",
        }), 400

    opened = trigger_gripper_open()
    order["gripper_open"] = opened
    order["package_delivered"] = opened
    if state.get("delivered_at") is None:
        state["delivered_at"] = time.time()

    return jsonify({
        "success": True,
        "message": "Pince ouverte et colis déposé.",
        "order": order,
    })
@app.route('/api/order/<order_id>', methods=['GET'])
def get_order_status(order_id):
    order = state["drone"].get("order")
    if not order or order.get("order_id") != order_id:
        return jsonify({"success": False, "message": "Commande introuvable ou terminée"}), 404

    return jsonify({
        "success": True,
        "order": order,
        "drone": state["drone"],
    })
from pathlib import Path
from flask import send_from_directory

SITE_DIR = Path(__file__).resolve().parent.parent / "site"

@app.route("/")
def serve_index():
    return send_from_directory(SITE_DIR, "index.html")

@app.route("/client.html")
@app.route("/site/client.html")
def serve_client():
    return send_from_directory(SITE_DIR, "client.html")

@app.route("/<path:filename>")
def serve_static(filename):
    if (SITE_DIR / filename).is_file():
        return send_from_directory(SITE_DIR, filename)
    return {"error": "Not found"}, 404
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5500, debug=True)
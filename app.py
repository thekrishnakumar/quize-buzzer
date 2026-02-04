from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room, leave_room
import logging

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret!'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

# In-memory storage
rooms = {}  # { room_code: { host_sid: str, players: { sid: name }, buzzer_state: { locked: bool, buzzed_by: name/None } } }

logging.basicConfig(level=logging.INFO)

@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('create_room')
def handle_create_room(data):
    room_code = data['room_code'].upper()
    if room_code in rooms:
        emit('error', {'message': 'Room already exists!'})
        return
    
    rooms[room_code] = {
        'host_sid': request.sid,
        'players': {},
        'buzzer_state': {'locked': True, 'buzzed_by': None}
    }
    join_room(room_code)
    emit('room_created', {'room_code': room_code})
    logging.info(f"Room {room_code} created by {request.sid}")

@socketio.on('join_room')
def handle_join_room(data):
    room_code = data['room_code'].upper()
    player_name = data['player_name']
    
    if room_code not in rooms:
        emit('error', {'message': 'Room not found!'})
        return
    
    join_room(room_code)
    rooms[room_code]['players'][request.sid] = player_name
    
    # Notify host/everyone of new player
    emit('player_joined', {'player_name': player_name, 'players': list(rooms[room_code]['players'].values())}, room=room_code)
    
    # Send current state to player
    current_state = rooms[room_code]['buzzer_state']
    emit('sync_state', current_state, to=request.sid)
    logging.info(f"Player {player_name} joined {room_code}")

@socketio.on('buzz')
def handle_buzz(data):
    room_code = data['room_code'].upper()
    
    if room_code not in rooms:
        return
        
    state = rooms[room_code]['buzzer_state']
    player_name = rooms[room_code]['players'].get(request.sid)
    
    if not state['locked'] and state['buzzed_by'] is None and player_name:
        state['buzzed_by'] = player_name
        state['locked'] = True
        emit('player_buzzed', {'player_name': player_name}, room=room_code)
        # Play sound on all clients? logic can be client side upon receiving event
        logging.info(f"Player {player_name} buzzed in {room_code}")

@socketio.on('reset_buzzer')
def handle_reset(data):
    room_code = data['room_code'].upper()
    
    if room_code in rooms and rooms[room_code]['host_sid'] == request.sid:
        rooms[room_code]['buzzer_state'] = {'locked': False, 'buzzed_by': None}
        emit('buzzer_reset', {}, room=room_code)
        logging.info(f"Room {room_code} reset")

@socketio.on('toggle_lock')
def handle_lock(data):
    room_code = data['room_code'].upper()
    locked = data['locked']
    
    if room_code in rooms and rooms[room_code]['host_sid'] == request.sid:
        rooms[room_code]['buzzer_state']['locked'] = locked
        emit('lock_toggled', {'locked': locked}, room=room_code)

@socketio.on('disconnect')
def handle_disconnect():
    # Handle cleanup if host or player disconnects
    for room_code, room_data in list(rooms.items()):
        if request.sid == room_data['host_sid']:
            # Host left, close room? Or keep it open? For now, keep open but maybe notify
            emit('host_left', {}, room=room_code)
            del rooms[room_code] # Simple cleanup
        elif request.sid in room_data['players']:
            player_name = room_data['players'][request.sid]
            del room_data['players'][request.sid]
            emit('player_left', {'player_name': player_name, 'players': list(room_data['players'].values())}, room=room_code)

if __name__ == '__main__':
    socketio.run(app, debug=True, port=5000)

import socket

SERVER_IP = "127.0.0.1"  # Change to server IP if remote
PORT = 5005

# 1. Create a TCP socket (SOCK_STREAM)
# Use 'with' to automatically close the socket when done
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client_socket:
    
    # 2. Connect to the server
    try:
        client_socket.connect((SERVER_IP, PORT))
    except ConnectionRefusedError:
        print(f"Error: Could not connect to {SERVER_IP}:{PORT}.")
        print("Is the server.py script running?")
        exit() # Exit the script if connection fails

    print(f"Connected to server at {SERVER_IP}:{PORT}")

    while True:
        msg = input("Client: ")
        
        # If user just presses Enter, quit
        if not msg:
            break
        
        # 3. Send data over the established connection
        client_socket.sendall(msg.encode())

        # 4. Receive the reply from the server
        data = client_socket.recv(1024)
        if not data:
            print("Server closed the connection.")
            break
            
        print("Server:", data.decode())

print("Connection closed.")
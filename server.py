import socket

HOST = "0.0.0.0"  # Listen on all interfaces
PORT = 5005

# 1. Create a TCP socket (SOCK_STREAM)
server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

# 2. Bind the socket to the address and port
server_socket.bind((HOST, PORT))

# 3. Listen for incoming connections (allow up to 5 pending connections)
server_socket.listen(5)
print(f"TCP Server listening on {HOST}:{PORT}")

while True:
    # 4. Accept a new connection
    #    This BLOCKS until a client connects
    #    'conn' is a new socket for this specific client
    #    'addr' is the client's address
    conn, addr = server_socket.accept()
    
    # Use 'with' to automatically close the 'conn' socket when done
    with conn:
        print(f"Connected by {addr}")
        
        while True:
            # 5. Receive data from this specific client
            #    This is a stream, not a single message
            data = conn.recv(1024)  
            
            # If recv() returns an empty bytestring, the client disconnected
            if not data:
                break
                
            print(f"Received from {addr}: {data.decode()}")

            # 6. Send the reply back to the *same* client
            reply = f"Hello, client! You said: {data.decode()}"
            conn.sendall(reply.encode()) 

        print(f"Connection with {addr} closed.")
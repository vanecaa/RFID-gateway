import socket, binascii, time

HEX = "020037002200730001002C84000E3000E20000001A11009403703ED7000602E20034120139040001D28AD40D2328BE141909080002FBAF"
data = binascii.unhexlify(HEX)

s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.connect(("127.0.0.1", 9001))
s.sendall(data)
s.close()
print("sent")

# Security notes

BurekOS is intended only for trusted local networks. HTTP Basic authentication transmits credentials without encryption. Do not port-forward it, expose it to the internet, or assume it is suitable for hostile networks. Do not commit `password.txt` or stored files. Both interfaces should be stopped and restarted after changing the password. The classic interface is experimental.
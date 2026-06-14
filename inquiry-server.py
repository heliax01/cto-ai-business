#!/usr/bin/env python3
import json
import subprocess
import sys
import traceback
from http.server import HTTPServer, BaseHTTPRequestHandler

def sql_escape(s):
    if s is None:
        return 'NULL'
    # Escape single quotes
    escaped = str(s).replace("'", "''")
    return f"'{escaped}'"

class InquiryRequestHandler(BaseHTTPRequestHandler):
    def _send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')

    def do_OPTIONS(self):
        self.send_response(200)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        try:
            if self.path == '/api/health':
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self._send_cors_headers()
                self.end_headers()
                response = {"status": "healthy"}
                self.wfile.write(json.dumps(response).encode('utf-8'))
                return
            elif self.path == '/api/inquiries':
                try:
                    result = subprocess.run(["team-db", "SELECT id, name, email_or_phone, message, machine, type, status, created_at, replied_at FROM inquiries ORDER BY created_at DESC"], capture_output=True, text=True, check=True)
                    inquiries = json.loads(result.stdout)
                except Exception as err:
                    raise Exception(f"Database error while fetching inquiries: {err}")
                self._send_json_response(200, inquiries)
                return
            else:
                self.send_response(404)
                self.send_header('Content-Type', 'application/json')
                self._send_cors_headers()
                self.end_headers()
                response = {"status": "error", "message": "Not Found"}
                self.wfile.write(json.dumps(response).encode('utf-8'))
                return
        except Exception as e:
            self._handle_error(e)

    def do_POST(self):
        try:
            if self.path == '/api/inquiry':
                content_length = int(self.headers.get('Content-Length', 0))
                if content_length == 0:
                    self._send_json_response(400, {"status": "error", "message": "Empty request body"})
                    return

                body = self.rfile.read(content_length).decode('utf-8')
                try:
                    data = json.loads(body)
                except json.JSONDecodeError:
                    self._send_json_response(400, {"status": "error", "message": "Invalid JSON"})
                    return

                # Validate required fields
                name = data.get('name')
                email_or_phone = data.get('email_or_phone')
                message = data.get('message')
                machine = data.get('machine', '')
                inquiry_type = data.get('type', 'quote')

                if not name or not isinstance(name, str) or not name.strip():
                    self._send_json_response(400, {"status": "error", "message": "Missing or empty required field: name"})
                    return

                if not email_or_phone or not isinstance(email_or_phone, str) or not email_or_phone.strip():
                    self._send_json_response(400, {"status": "error", "message": "Missing or empty required field: email_or_phone"})
                    return

                if not message or not isinstance(message, str) or not message.strip():
                    self._send_json_response(400, {"status": "error", "message": "Missing or empty required field: message"})
                    return

                if inquiry_type not in ('quote', 'sell'):
                    self._send_json_response(400, {"status": "error", "message": "Field 'type' must be either 'quote' or 'sell'"})
                    return

                # Store in team-db
                # Table: inquiries (id, name, email_or_phone, message, machine, type, status, created_at)
                sql = (
                    f"INSERT INTO inquiries (name, email_or_phone, message, machine, type, status) "
                    f"VALUES ({sql_escape(name.strip())}, {sql_escape(email_or_phone.strip())}, "
                    f"{sql_escape(message.strip())}, {sql_escape(machine.strip() if machine else '')}, "
                    f"{sql_escape(inquiry_type)}, 'new')"
                )

                # Run team-db CLI
                try:
                    result = subprocess.run(["team-db", sql], capture_output=True, text=True, check=True)
                    # team-db returns mutation output as JSON empty array [] on success, or raises an error
                except subprocess.CalledProcessError as err:
                    raise Exception(f"Database error while executing team-db: {err.stderr or err.stdout}")

                # Retrieve the last inserted ID to return it
                try:
                    id_result = subprocess.run(["team-db", "SELECT MAX(id) as id FROM inquiries"], capture_output=True, text=True, check=True)
                    id_data = json.loads(id_result.stdout)
                    last_id = id_data[0]['id'] if id_data else None
                except Exception as id_err:
                    print(f"Warning: could not get max id: {id_err}", file=sys.stderr)
                    last_id = None

                self._send_json_response(200, {"status": "ok", "id": last_id})
                return
            elif self.path == '/api/inquiry/mark':
                content_length = int(self.headers.get('Content-Length', 0))
                if content_length == 0:
                    self._send_json_response(400, {"status": "error", "message": "Empty request body"})
                    return

                body = self.rfile.read(content_length).decode('utf-8')
                try:
                    data = json.loads(body)
                except json.JSONDecodeError:
                    self._send_json_response(400, {"status": "error", "message": "Invalid JSON"})
                    return

                inquiry_id = data.get('id')
                if inquiry_id is None:
                    self._send_json_response(400, {"status": "error", "message": "Missing 'id'"})
                    return

                try:
                    inquiry_id = int(inquiry_id)
                except ValueError:
                    self._send_json_response(400, {"status": "error", "message": "'id' must be an integer"})
                    return

                # Update status and replied_at in team-db
                sql = f"UPDATE inquiries SET status = 'replied', replied_at = datetime('now') WHERE id = {inquiry_id}"
                try:
                    subprocess.run(["team-db", sql], capture_output=True, text=True, check=True)
                except subprocess.CalledProcessError as err:
                    raise Exception(f"Database error while executing team-db: {err.stderr or err.stdout}")

                self._send_json_response(200, {"status": "ok"})
                return
            else:
                self._send_json_response(404, {"status": "error", "message": "Not Found"})
                return
        except Exception as e:
            self._handle_error(e)

    def _send_json_response(self, status_code, data):
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def _handle_error(self, e):
        print("Exception occurred in handler:", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        try:
            self._send_json_response(500, {
                "status": "error",
                "message": str(e),
                "traceback": traceback.format_exc()
            })
        except Exception:
            pass

def run(port=3001):
    server_address = ('', port)
    httpd = HTTPServer(server_address, InquiryRequestHandler)
    print(f"Starting inquiry capture server on port {port}...", file=sys.stderr)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.", file=sys.stderr)
        sys.exit(0)

if __name__ == '__main__':
    port = 3001
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass
    run(port)

# from flask import Flask, request, jsonify

# app = Flask(__name__)

# # ----------- ICICI-style Authentication -----------
# VALID_CLIENT_ID = "ICICI123"
# VALID_API_KEY = "APIKEY12345"

# # ----------- Dummy Claim Database -----------
# claims_data = {
#     "CLM1001": {
#         "claim_number": "CLM1001",
#         "policy_number": "POL1001",
#         "status": "APPROVED",
#         "approved_amount": 45000,
#         "hospital": "Fortis Hospital, Mumbai",
#         "last_updated": "2024-02-10"
#     },
#     "CLM1002": {
#         "claim_number": "CLM1002",
#         "policy_number": "POL1002",
#         "status": "rejected",
#         "approved_amount": 45000,
#         "hospital": "Fortis Hospital, Mumbai",
#         "last_updated": "2024-02-10"
#     }

# }

# @app.route("/icici/claim/status", methods=["POST"])
# def claim_status():
#     headers = request.headers

#     # Authentication
#     if headers.get("x-client-id") != VALID_CLIENT_ID or headers.get("x-api-key") != VALID_API_KEY:
#         return jsonify({"status": "ERROR", "message": "Unauthorized"}), 401

#     data = request.json
#     claim_no = data.get("claim_number")

#     if claim_no in claims_data:
#         return jsonify({"status": "SUCCESS", "data": claims_data[claim_no]})
#     else:
#         return jsonify({"status": "ERROR", "message": "Claim Not Found"}), 404


# if __name__ == "__main__":
#     print("Dummy ICICI API Running on port 5002")
#     app.run(port=5002, debug=True)
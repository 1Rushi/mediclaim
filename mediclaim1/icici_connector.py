# import requests
# import json

# class ICICILombardConnector:
#     def __init__(self):
#         self.base_url = "https://api.icicilombard.com/v1" # This changes for Production
#         self.client_id = "YOUR_CLIENT_ID"
#         self.client_secret = "YOUR_CLIENT_SECRET"
#         self.token = None

#     def get_auth_token(self):
#         """Authenticates with ICICI and stores the Bearer Token"""
#         url = f"{self.base_url}/oauth/token"
#         payload = {
#             "grant_type": "client_credentials",
#             "client_id": self.client_id,
#             "client_secret": self.client_secret
#         }
#         response = requests.post(url, data=payload)
#         if response.status_code == 200:
#             self.token = response.json().get("access_token")
#             return self.token
#         return None

#     def create_policy_proposal(self, employee_data):
#         """Sends employee details to ICICI to generate a policy"""
#         if not self.token:
#             self.get_auth_token()

#         url = f"{self.base_url}/policies/create"
#         headers = {
#             "Authorization": f"Bearer {self.token}",
#             "Content-Type": "application/json"
#         }
        
#         # Mapping your HRMS data to ICICI's expected format
#         payload = {
#             "InsuredName": employee_data['name'],
#             "DateOfBirth": employee_data['dob'],
#             "SumInsured": employee_data['sum_insured'],
#             "PlanType": "GroupHealthInsurance"
#         }

#         response = requests.post(url, headers=headers, json=payload)
#         return response.json()

#     def prepare_for_icici(employee):
#     return {
#         "FirstName": employee.name.split()[0],
#         "LastName": employee.name.split()[-1] if len(employee.name.split()) > 1 else "",
#         "DOB": employee.dob.strftime('%Y-%m-%d'), # Ensures YYYY-MM-DD
#         "Gender": "M" if employee.gender.lower() == 'male' else "F",
#         "Pincode": str(employee.zip_code)
#     }
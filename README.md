# Smart City Problem Solver – CivicFix
Windows: extract the ZIP, open the folder containing app.py and requirements.txt in VS Code, then run:
```
python -m pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000
Register a citizen, log in and submit a report. Admin login is separate:
admin@smartcity.local / Admin@123
Admin can update report status. Citizen sees updates on refresh. Data is stored in smart_city.db.
Local demonstration only. Set a strong SECRET_KEY and change the demo admin password before deployment.

## Four future-scope features (prototype)
1. Photo check: optional JPEG/PNG uploads are format-validated; admins can manually verify or reject them. This is not AI authenticity detection.
2. Map: optional browser geolocation (permission required, localhost or HTTPS) or manual coordinates; OpenStreetMap embeds require internet. Landmark remains required.
4. Language selector: English, Telugu and Hindi for selected navigation and report form labels; other text remains English.

Photos are stored in uploads/ and served only to the report owner or an admin. Keep uploads/ and smart_city.db persistent when deploying. Do not commit secrets or citizen data. This is a local prototype, not production-ready; change demo credentials and configure a strong SECRET_KEY before deployment.
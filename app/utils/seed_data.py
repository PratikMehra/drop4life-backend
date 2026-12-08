from datetime import date, timedelta
from app.database import supabase
from app.utils.security import hash_password

def seed_bhopal_demo_data():
    default_pw = hash_password("drop4life123")
    recent_date = (date.today() - timedelta(days=35)).isoformat()   # 90-day rule mein skip hoga
    old_date = (date.today() - timedelta(days=120)).isoformat()     # Eligible hai

    sample_users = [
        {
            "full_name": "Inspector Rajesh Verma",
            "email": "rajesh.police@drop4life.in",
            "phone": "+91-9826011101",
            "password_hash": default_pw,
            "role": "police",
            "blood_group": "O-",
            "college_or_station": "Habibganj Police Station, Bhopal",
            "last_donated_date": old_date,
            "current_lat": 23.2295,
            "current_lng": 77.4385,
            "is_active": True,
            "points": 420,
            "total_donations": 6,
        },
        {
            "full_name": "Rahul Sharma",
            "email": "rahul.manit@drop4life.in",
            "phone": "+91-9826011102",
            "password_hash": default_pw,
            "role": "student_volunteer",
            "blood_group": "O+",
            "college_or_station": "MANIT Bhopal",
            "last_donated_date": old_date,
            "current_lat": 23.2140,
            "current_lng": 77.4410,
            "is_active": True,
            "points": 310,
            "total_donations": 4,
        },
        {
            "full_name": "Priya Tiwari",
            "email": "priya.lnct@drop4life.in",
            "phone": "+91-9826011103",
            "password_hash": default_pw,
            "role": "student_volunteer",
            "blood_group": "A+",
            "college_or_station": "LNCT Bhopal",
            "last_donated_date": None,
            "current_lat": 23.2490,
            "current_lng": 77.4020,
            "is_active": True,
            "points": 240,
            "total_donations": 3,
        },
        {
            "full_name": "Aman Singh",
            "email": "aman.rgpv@drop4life.in",
            "phone": "+91-9826011104",
            "password_hash": default_pw,
            "role": "student_volunteer",
            "blood_group": "B+",
            "college_or_station": "UIT RGPV Bhopal",
            "last_donated_date": old_date,
            "current_lat": 23.2580,
            "current_lng": 77.3950,
            "is_active": True,
            "points": 190,
            "total_donations": 2,
        },
        {
            "full_name": "Constable Vikram Patel",
            "email": "vikram.police@drop4life.in",
            "phone": "+91-9826011105",
            "password_hash": default_pw,
            "role": "police",
            "blood_group": "A-",
            "college_or_station": "MP Nagar Thana, Bhopal",
            "last_donated_date": None,
            "current_lat": 23.2338,
            "current_lng": 77.4348,
            "is_active": True,
            "points": 380,
            "total_donations": 5,
        },
        {
            "full_name": "Karan Joshi (90-Day Cooldown)",
            "email": "karan.cooldown@drop4life.in",
            "phone": "+91-9826011106",
            "password_hash": default_pw,
            "role": "student_volunteer",
            "blood_group": "O-",
            "college_or_station": "IES College Bhopal",
            "last_donated_date": recent_date,
            "current_lat": 23.2100,
            "current_lng": 77.4520,
            "is_active": True,
            "points": 150,
            "total_donations": 2,
        },
    ]

    inserted = 0
    for u in sample_users:
        exists = supabase.table("users").select("id").eq("email", u["email"]).execute()
        if not exists.data:
            supabase.table("users").insert(u).execute()
            inserted += 1

    # Ek sample Cross-Swap request bhi seed karein (Needs B+, Offers O+)
    swap_exists = (
        supabase.table("emergency_requests")
        .select("id")
        .eq("hospital_name", "Hamidia Hospital (Swap Request)")
        .execute()
    )
    if not swap_exists.data:
        supabase.table("emergency_requests").insert({
            "raw_sos_text": "Need B+ at Hamidia Hospital, family donor can give O+ in exchange",
            "required_blood_group": "B+",
            "component": "Whole Blood",
            "units_needed": 1,
            "urgency": "HIGH",
            "hospital_name": "Hamidia Hospital (Swap Request)",
            "lat": 23.2625,
            "lng": 77.3887,
            "is_ai_verified": True,
            "ocr_confidence": 88,
            "swap_offered_blood_group": "O+",
            "status": "Pending",
        }).execute()

    return {"volunteers_added": inserted, "message": "Bhopal demo volunteers & swap request ready!"}
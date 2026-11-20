from app.application_tracker import get_application_statistics

statistics = get_application_statistics()

print("\n===== APPLICATION STATISTICS =====")

print("Total Applications:", statistics["total"])
print("Prepared:", statistics["Prepared"])
print("Applied:", statistics["Applied"])
print("Interviews:", statistics["Interview"])
print("Rejected:", statistics["Rejected"])
print("Accepted:", statistics["Accepted"])
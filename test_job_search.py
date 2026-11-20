
from agents.job_search_agent import search_jobs


print("Searching for Python Developer jobs in Germany...")

results = search_jobs(
    keyword="Python Developer",
    location="Deutschland",
    size=10
)

if results:
    print("\nConnection successful!")
    print("\nResponse type:", type(results))
    print("\nResponse keys:", results.keys())

    print("\nRaw response:")
    print(results)
else:
    print("\nNo results returned. Check the connection or endpoint.")

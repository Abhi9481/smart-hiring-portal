"""Sample openings, added once on first start. Edit or close them in the manager portal."""
NICE_FRESHER = "Docker\nLinux"
NICE_SENIOR = "Docker\nAWS|Azure|GCP"

# title, location, minimum years, description, required skills
FRESHER = [
    ("Junior Python Developer", "Bengaluru", "Build and fix backend features in Python.", "Python|Flask|Django\nSQL|MySQL|PostgreSQL\nGit|GitHub\nOOP|Object Oriented"),
    ("Frontend Developer Trainee", "Bengaluru", "Turn designs into responsive web pages.", "HTML|HTML5\nCSS|CSS3\nJavaScript|JS\nGit|GitHub"),
    ("Associate Full Stack Developer", "Hyderabad", "Work across a Flask backend and a web frontend.", "Python\nFlask|Django\nHTML|HTML5\nJavaScript|JS\nSQL|MySQL|PostgreSQL|SQLite"),
    ("Junior Java Developer", "Pune", "Develop services in Java with a mentor.", "Java\nSpring|Spring Boot\nSQL|MySQL\nGit|GitHub"),
    ("AI ML Trainee", "Bengaluru", "Prepare data and train models.", "Python\nMachine Learning|ML\nNumPy\nPandas\nScikit-learn|sklearn"),
    ("Data Analyst Trainee", "Chennai", "Report on business data.", "SQL\nExcel\nPython\nPower BI|Tableau"),
    ("QA Engineer Trainee", "Mysuru", "Write and run test cases.", "Testing|QA\nTest Cases\nSelenium|Playwright\nSQL"),
    ("DevOps Trainee", "Remote", "Help run builds and servers.", "Linux\nGit|GitHub\nDocker\nBash|Shell"),
    ("Cybersecurity Analyst Trainee", "Bengaluru", "Monitor alerts and report risks.", "Networking|TCP/IP\nLinux\nOWASP\nPython"),
    ("Technical Support Associate", "Mysuru", "Solve customer issues.", "Communication\nTroubleshooting\nSQL\nWindows|Linux"),
]
EXPERIENCED = [
    ("Senior Python Developer", "Bengaluru", 4, "Design backend services and review code.", "Python\nFlask|Django|FastAPI\nSQL|PostgreSQL\nREST API|REST APIs\nGit"),
    ("Full Stack Engineer", "Hyderabad", 2, "Own features from database to browser.", "Python\nReact|ReactJS\nJavaScript|JS\nSQL|PostgreSQL\nREST API|REST APIs"),
    ("React Developer", "Remote", 2, "Build the product interface.", "React|ReactJS\nJavaScript|JS\nTypeScript\nHTML|HTML5\nCSS|CSS3"),
    ("Java Backend Engineer", "Pune", 3, "Build reliable Java microservices.", "Java\nSpring Boot\nMicroservices\nSQL\nREST API|REST APIs"),
    ("Machine Learning Engineer", "Bengaluru", 3, "Ship models to production.", "Python\nMachine Learning|ML\nTensorFlow|PyTorch\nDocker\nSQL"),
    ("Data Engineer", "Chennai", 3, "Build data pipelines.", "Python\nSQL\nSpark|PySpark\nETL\nAWS|Azure|GCP"),
    ("DevOps Engineer", "Remote", 3, "Automate deployments and monitoring.", "Docker\nKubernetes\nCI/CD\nAWS|Azure|GCP\nLinux"),
    ("QA Automation Lead", "Mysuru", 5, "Lead test automation.", "Selenium|Playwright\nPython|Java\nTest Automation\nCI/CD\nAPI Testing"),
    ("Security Engineer", "Bengaluru", 3, "Secure applications and infrastructure.", "OWASP\nPenetration Testing\nNetworking\nLinux\nPython"),
    ("Engineering Manager", "Bengaluru", 8, "Lead a team of engineers.", "Team Leadership|Team Lead\nAgile|Scrum\nSystem Design\nMentoring\nStakeholder Management"),
]


def _extra(nice, required):
    """Do not count a skill twice."""
    return "\n".join(n for n in nice.split("\n") if n not in required.split("\n"))


def rows():
    for title, place, about, skills in FRESHER:
        yield (title, "fresher", 0, place, about, skills, _extra(NICE_FRESHER, skills))
    for title, place, years, about, skills in EXPERIENCED:
        yield (title, "experienced", years, place, about, skills, _extra(NICE_SENIOR, skills))


def add_sample_jobs(db):
    """Runs only once, so jobs you edit or close stay that way."""
    with db.connect() as con:
        if con.execute("SELECT 1 FROM meta WHERE key='sample_jobs'").fetchone():
            return
        con.executemany(
            "INSERT OR IGNORE INTO jobs (title,level,min_years,location,description,required_skills,nice_skills)"
            " VALUES (?,?,?,?,?,?,?)", list(rows()))
        con.execute("INSERT INTO meta VALUES ('sample_jobs','1')")

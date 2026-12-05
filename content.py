"""
Everything Nova SAYS lives in this file.

Edit text, quiz questions, notes, flashcards, arena rules, ranks and badges here.
You never need to touch app.py, arena.py, the HTML or the JavaScript to change
what Nova knows.

Rules (the app checks them when it starts and tells you exactly what is wrong):
  * Every quiz question has exactly 4 options and an answer of "A", "B", "C" or "D".
  * "accept" (optional) lists typed answers that count as right in Recall mode.
    Only questions with "accept" appear in Recall mode.
  * Every flashcard has a "front" and a "back".
  * Topic names and question texts must be unique.

After editing, run the checks:   python -m unittest discover -s tests
"""

APP_NAME = "Nova"

# Shown in the Level dropdown. The first one is the default.
LEVELS = ["Beginner", "Intermediate", "Advanced"]

# The buttons on the empty chat screen. Each one sends its text as a message.
SUGGESTIONS = [
    "Explain DBMS like I'm new to it",
    "Quiz me on Python",
    "Java vs JavaScript — what's the difference?",
    "Make me a 45-minute study plan",
]

GREETING = (
    "Hi! I'm Nova, your study assistant.\n\n"
    "Ask me to **explain** a concept, **quiz** you, or make a **study plan**. "
    "I know Python, HTML, CSS, JavaScript, Java, SQL and DBMS especially well."
)

STUDY_PLAN = (
    "**45-minute study plan**\n\n"
    "1. **10 min** — Read the definition and key features of one topic.\n"
    "2. **10 min** — Write three key points in your own words.\n"
    "3. **10 min** — Work through one small example.\n"
    "4. **10 min** — Take a quiz without notes (say “quiz me on Python”).\n"
    "5. **5 min** — Summarise what you learned and note one doubt.\n\n"
    "Suggested order: HTML → CSS → JavaScript → Python → SQL → DBMS → Java."
)

# Used when there is no Gemini key (or Gemini is down) and the topic is unknown.
UNKNOWN_REPLY = (
    "I don't have notes on that yet. Offline, I can help with Python, HTML, CSS, "
    "JavaScript, Java, SQL and DBMS. Try “Explain SQL” or “Quiz me on HTML”."
)

QUIZ_TOPIC_PROMPT = (
    "Which topic? I have quizzes on Python, HTML, CSS, JavaScript, Java, SQL and DBMS. "
    "For example: “Quiz me on Python”."
)


# Background look when no single topic is picked ("Any topic").
ANY_TOPIC_LOOK = {"colors": ["#7c5cff", "#2f81f7"], "glyphs": ["✦", "</>", "{ }", ">>>", "SELECT", "=>", "class", "ACID"]}


def q(question, options, answer, why, accept=None):
    """One multiple-choice question. accept = typed answers allowed in Recall mode."""
    item = {"question": question, "options": options, "answer": answer, "why": why}
    if accept:
        item["accept"] = accept
    return item


# ---------------------------------------------------------------------------
# TOPICS
# name       – shown in the Topic dropdown
# aliases    – words that mean this topic in a message (lowercase, whole words)
# notes      – offline answer when Gemini is not available
# quiz       – multiple-choice questions, written with q(...)
# flashcards – offline flashcards
# ---------------------------------------------------------------------------
TOPICS = [
    {
        "name": "Python",
        "aliases": ["python", "pyhton"],
        "look": {"colors": ["#3b82f6", "#facc15"], "glyphs": [">>>", "def", "import", "self", "lambda", "[ ]", "print()", "for x in"]},
        "notes": (
            "**Python** is a high-level, general-purpose programming language designed "
            "to be easy to read and write.\n\n"
            "**Key features**\n"
            "- **Simple syntax** — code reads almost like English.\n"
            "- **Interpreted** — runs line by line, no separate compile step.\n"
            "- **Versatile** — web apps, automation, data science and AI.\n"
            "- **Huge library ecosystem** — ready-made tools for almost anything.\n\n"
            "Example: `print(\"Hello, world!\")` shows text on the screen."
        ),
        "quiz": [
            q("What does `len('Nova')` return?", ["3", "4", "5", "An error"], "B",
              "'Nova' has four characters, so len() returns 4.", accept=["4", "four"]),
            q("Which keyword defines a function in Python?", ["func", "function", "def", "lambda only"], "C",
              "Functions are defined with `def name():`.", accept=["def"]),
            q("Which of these is a mutable type?", ["tuple", "str", "int", "list"], "D",
              "Lists can be changed after creation; tuples, strings and ints cannot."),
            q("Which symbol starts a comment in Python?", ["`//`", "`#`", "`/*`", "`--`"], "B",
              "Everything after `#` on a line is a comment.", accept=["#", "hash"]),
            q("What does `type(3.0)` return?", ["`<class 'int'>`", "`<class 'float'>`", "`<class 'str'>`", "`<class 'double'>`"], "B",
              "Any number with a decimal point is a float.", accept=["float"]),
            q("Which loop walks over each item of a list directly?", ["`for`", "`while`", "`do-while`", "`repeat`"], "A",
              "`for item in my_list:` visits every item in order.", accept=["for"]),
            q("What is `7 // 2`?", ["3.5", "3", "4", "3.0"], "B",
              "`//` is floor division: it drops the decimal part.", accept=["3", "three"]),
            q("Which of these creates a dictionary?", ["`[1, 2]`", "`(1, 2)`", "`{'a': 1}`", "`<a, 1>`"], "C",
              "Dictionaries use curly braces with `key: value` pairs."),
            q("In a try block, which keyword catches errors?", ["`catch`", "`except`", "`error`", "`handle`"], "B",
              "Python uses `try:` … `except SomeError:`.", accept=["except"]),
            q("What does `pip` do?", ["Runs tests", "Installs packages", "Compiles code", "Formats code"], "B",
              "`pip install name` downloads packages from PyPI.", accept=["install", "installs", "installs packages"]),
            q("Which is NOT a valid variable name?", ["`my_var`", "`_count`", "`2nd_place`", "`total2`"], "C",
              "Variable names cannot start with a digit."),
            q("What numbers does `range(3)` produce?", ["1, 2, 3", "0, 1, 2", "0, 1, 2, 3", "3"], "B",
              "`range(n)` starts at 0 and stops before n."),
            q("Which list method adds an item to the end?", ["`push()`", "`add()`", "`append()`", "`insert()`"], "C",
              "`my_list.append(x)` adds x at the end.", accept=["append"]),
            q("What is `bool('')`?", ["True", "False", "None", "An error"], "B",
              "Empty strings, 0, None and empty lists are all falsy.", accept=["false"]),
            q("Which keyword creates a class?", ["`struct`", "`object`", "`class`", "`def`"], "C",
              "`class Dog:` defines a new class.", accept=["class"]),
        ],
        "flashcards": [
            {"front": "What kind of language is Python?", "back": "High-level, interpreted, general-purpose."},
            {"front": "How do you define a function?", "back": "`def greet(name):` followed by an indented body."},
            {"front": "List vs tuple?", "back": "Lists are mutable `[ ]`; tuples are immutable `( )`."},
            {"front": "What does `pip` do?", "back": "Installs Python packages from PyPI."},
        ],
    },
    {
        "name": "HTML",
        "aliases": ["html"],
        "look": {"colors": ["#f97316", "#ef4444"], "glyphs": ["</>", "<div>", "<h1>", "<a href>", "<body>", "<img>", "<p>", "<ul>"]},
        "notes": (
            "**HTML** (HyperText Markup Language) gives a web page its structure and content. "
            "It is a markup language, not a programming language.\n\n"
            "**A basic page has**\n"
            "- `<html>` — the whole document\n"
            "- `<head>` — title and links to CSS\n"
            "- `<body>` — everything you see\n\n"
            "Common tags: `<h1>` heading, `<p>` paragraph, `<a>` link, `<img>` image."
        ),
        "quiz": [
            q("Which tag creates the largest heading by default?", ["`<head>`", "`<heading>`", "`<h1>`", "`<title>`"], "C",
              "`<h1>` is the most important and largest heading.", accept=["h1"]),
            q("Which tag creates a link?", ["`<link>`", "`<a>`", "`<href>`", "`<url>`"], "B",
              "`<a href=\"...\">` creates a hyperlink. `<link>` connects files like CSS.", accept=["<a>", "anchor"]),
            q("Where does visible page content go?", ["`<head>`", "`<meta>`", "`<body>`", "`<title>`"], "C",
              "Everything the user sees goes inside `<body>`.", accept=["body"]),
            q("Which attribute gives an image its alternative text?", ["`src`", "`alt`", "`title`", "`href`"], "B",
              "`alt` describes the image for screen readers and when it fails to load.", accept=["alt"]),
            q("What does HTML stand for?", ["HyperText Markup Language", "High Tech Modern Language",
                                            "Hyperlink Text Making Language", "Home Tool Markup Language"], "A",
              "HyperText Markup Language.", accept=["hypertext markup language"]),
            q("Which tag makes a numbered list?", ["`<ul>`", "`<ol>`", "`<li>`", "`<dl>`"], "B",
              "`<ol>` is an ordered (numbered) list; `<ul>` is bulleted.", accept=["ol"]),
            q("Which tag creates a table row?", ["`<td>`", "`<th>`", "`<tr>`", "`<row>`"], "C",
              "`<tr>` is a table row; `<td>` is a cell inside it.", accept=["tr"]),
            q("Which attribute opens a link in a new tab?", ["`href=\"_new\"`", "`target=\"_blank\"`", "`rel=\"tab\"`", "`new=\"true\"`"], "B",
              "`target=\"_blank\"` opens the link in a new tab."),
            q("Which input type hides the characters you type?", ["`text`", "`hidden`", "`password`", "`secret`"], "C",
              "`<input type=\"password\">` shows dots instead of letters.", accept=["password"]),
            q("What does `<br>` do?", ["Bold text", "Line break", "Adds a border", "Adds a bullet"], "B",
              "`<br>` starts a new line.", accept=["line break", "break", "new line"]),
            q("Which tag is a generic block container?", ["`<span>`", "`<div>`", "`<section>`", "`<p>`"], "B",
              "`<div>` is a block container with no meaning of its own.", accept=["div"]),
            q("Which semantic tag holds navigation links?", ["`<nav>`", "`<menu>`", "`<links>`", "`<navigation>`"], "A",
              "`<nav>` marks a block of navigation links.", accept=["nav"]),
            q("Where does the `<title>` tag go?", ["`<body>`", "`<footer>`", "`<head>`", "`<main>`"], "C",
              "`<title>` belongs in `<head>`; it shows in the browser tab.", accept=["head"]),
            q("How do you connect an external CSS file?", ["`<style src=\"a.css\">`", "`<link rel=\"stylesheet\" href=\"a.css\">`",
                                                          "`<css>a.css</css>`", "`<script src=\"a.css\">`"], "B",
              "`<link rel=\"stylesheet\">` in `<head>` loads a CSS file."),
            q("Which attribute uniquely identifies one element?", ["`class`", "`id`", "`name`", "`key`"], "B",
              "An `id` must be unique on the page; classes can repeat.", accept=["id"]),
        ],
        "flashcards": [
            {"front": "What does HTML stand for?", "back": "HyperText Markup Language."},
            {"front": "`<head>` vs `<body>`?", "back": "`<head>` holds page info; `<body>` holds visible content."},
            {"front": "Tag for an image?", "back": "`<img src=\"photo.jpg\" alt=\"description\">`"},
            {"front": "Is HTML a programming language?", "back": "No — it is a markup language for structure."},
        ],
    },
    {
        "name": "CSS",
        "aliases": ["css"],
        "look": {"colors": ["#6366f1", "#06b6d4"], "glyphs": ["{ }", "#id", ".class", "flex", "grid", ":hover", "rem", "z-index"]},
        "notes": (
            "**CSS** (Cascading Style Sheets) controls how HTML looks: colours, fonts, "
            "spacing, layout and animation.\n\n"
            "**Three ways to add CSS**\n"
            "- **Inline** — on one element with `style=\"...\"`\n"
            "- **Internal** — in a `<style>` block\n"
            "- **External** — in a separate `.css` file (best for real projects)\n\n"
            "Example: `h1 { color: purple; }` makes every `<h1>` purple."
        ),
        "quiz": [
            q("Which property changes text colour?", ["`font-style`", "`background`", "`color`", "`text-size`"], "C",
              "`color` sets the text (foreground) colour.", accept=["color", "colour"]),
            q("Which selector targets an element with id=\"main\"?", ["`.main`", "`#main`", "`main`", "`*main`"], "B",
              "`#` selects by id, `.` selects by class.", accept=["#main"]),
            q("Which layout system arranges items in one row or column?", ["Flexbox", "Float", "Table", "Position"], "A",
              "Flexbox lays items out along a single axis.", accept=["flexbox", "flex"]),
            q("Which property adds space inside the border?", ["`margin`", "`padding`", "`gap`", "`spacing`"], "B",
              "Padding is inside the border; margin is outside.", accept=["padding"]),
            q("Which property adds space outside the border?", ["`padding`", "`margin`", "`border`", "`outline`"], "B",
              "Margin pushes other elements away.", accept=["margin"]),
            q("Which hides an element AND removes its space?", ["`visibility: hidden`", "`display: none`", "`opacity: 0`", "`hidden: true`"], "B",
              "`display: none` removes it from the layout; `visibility: hidden` keeps the gap.", accept=["display none"]),
            q("Which selector targets elements with class \"card\"?", ["`#card`", "`.card`", "`card`", "`*card`"], "B",
              "A dot selects by class.", accept=[".card"]),
            q("Which unit is relative to the root font size?", ["`px`", "`em`", "`rem`", "`%`"], "C",
              "`rem` = root em, based on the `<html>` font size.", accept=["rem"]),
            q("Which property makes text bold?", ["`font-weight`", "`text-bold`", "`font-style`", "`bold`"], "A",
              "`font-weight: bold;` (or 700).", accept=["font-weight"]),
            q("Which layout is two-dimensional (rows AND columns)?", ["Flexbox", "Grid", "Float", "Inline"], "B",
              "CSS Grid controls rows and columns together.", accept=["grid"]),
            q("Which position keeps an element in place while scrolling?", ["`static`", "`relative`", "`absolute`", "`fixed`"], "D",
              "`position: fixed` sticks to the viewport.", accept=["fixed"]),
            q("Which selector has the highest specificity?", ["Element", "Class", "Id", "Universal (`*`)"], "C",
              "Id beats class, class beats element.", accept=["id"]),
            q("What does `z-index` control?", ["Font size", "Stacking order", "Zoom level", "Width"], "B",
              "Higher `z-index` sits on top of lower ones.", accept=["stacking order", "stacking", "layer order"]),
            q("Which rule applies styles only on certain screen sizes?", ["`@import`", "`@media`", "`@font-face`", "`@keyframes`"], "B",
              "Media queries like `@media (max-width: 600px)` make pages responsive.", accept=["@media", "media query", "media"]),
            q("What is the box model order from the inside out?", ["content → padding → border → margin", "content → margin → border → padding",
                                                                   "padding → content → border → margin", "border → padding → content → margin"], "A",
              "Content, then padding, then border, then margin."),
        ],
        "flashcards": [
            {"front": "What does CSS stand for?", "back": "Cascading Style Sheets."},
            {"front": "Class vs id selector?", "back": "`.card` matches many elements; `#header` matches one."},
            {"front": "The box model, outside in?", "back": "Margin → border → padding → content."},
            {"front": "Best way to add CSS to a site?", "back": "An external `.css` file linked in `<head>`."},
        ],
    },
    {
        "name": "JavaScript",
        "aliases": ["javascript", "js"],
        "look": {"colors": ["#eab308", "#f97316"], "glyphs": ["=>", "const", "let", "async", "await", "===", "( ) =>", "{ ... }"]},
        "notes": (
            "**JavaScript** makes web pages interactive. It reacts to clicks, checks forms, "
            "updates content and talks to servers.\n\n"
            "**Used for** menus, calculators, games, chat apps and live notifications.\n\n"
            "JavaScript and Java are **different languages**: JavaScript mainly runs in browsers, "
            "Java is common for Android, enterprise and backend systems.\n\n"
            "Example: `button.addEventListener('click', () => alert('Hi'))`"
        ),
        "quiz": [
            q("What is JavaScript mainly used for on a website?",
              ["Adding interactivity", "Running a database server", "Replacing HTML", "Printing documents"], "A",
              "JavaScript responds to user actions and updates the page."),
            q("Which keyword declares a variable that cannot be reassigned?", ["`var`", "`let`", "`const`", "`static`"], "C",
              "`const` bindings cannot be reassigned.", accept=["const"]),
            q("What does `===` check?", ["Only value", "Value and type", "Only type", "Assignment"], "B",
              "`===` is strict equality: same value and same type.", accept=["value and type", "type and value"]),
            q("Which prints to the browser console?", ["`print()`", "`console.log()`", "`echo()`", "`log.console()`"], "B",
              "`console.log(x)` writes to the developer console.", accept=["console.log"]),
            q("What is `typeof null`?", ["\"null\"", "\"undefined\"", "\"object\"", "\"number\""], "C",
              "A famous quirk: `typeof null` is \"object\".", accept=["object"]),
            q("Which array method adds an item to the end?", ["`push()`", "`append()`", "`add()`", "`insert()`"], "A",
              "`arr.push(x)` adds x at the end.", accept=["push"]),
            q("Which keyword declares a block-scoped variable you CAN reassign?", ["`var`", "`let`", "`const`", "`def`"], "B",
              "`let` is block-scoped and reassignable.", accept=["let"]),
            q("Which event fires when a button is clicked?", ["`hover`", "`click`", "`press`", "`submit`"], "B",
              "`button.addEventListener('click', ...)`.", accept=["click", "onclick"]),
            q("What does `JSON.parse()` do?", ["Object → string", "String → object", "Deletes JSON", "Validates HTML"], "B",
              "`JSON.parse` turns a JSON string into a JavaScript value; `JSON.stringify` does the reverse."),
            q("Which method selects an element using a CSS selector?", ["`getElementByCss()`", "`querySelector()`", "`selectElement()`", "`findElement()`"], "B",
              "`document.querySelector('.card')` returns the first match.", accept=["queryselector"]),
            q("What is `[1, 2, 3].length`?", ["2", "3", "4", "undefined"], "B",
              "The array has three items.", accept=["3", "three"]),
            q("Which function runs code once after a delay?", ["`setTimeout()`", "`setInterval()`", "`delay()`", "`wait()`"], "A",
              "`setTimeout(fn, 1000)` runs fn after one second; `setInterval` repeats.", accept=["settimeout"]),
            q("Which is a valid arrow function?", ["`function => x`", "`(x) => x * 2`", "`x -> x * 2`", "`def x: x * 2`"], "B",
              "Arrow functions use `=>`."),
            q("What does `NaN` mean?", ["Null and None", "Not a Number", "New array Node", "No assigned name"], "B",
              "`NaN` is the result of invalid maths, like `0 / 0`.", accept=["not a number"]),
            q("Which keyword waits for a promise inside an async function?", ["`wait`", "`await`", "`then`", "`yield`"], "B",
              "`const data = await fetch(url);`", accept=["await"]),
        ],
        "flashcards": [
            {"front": "`let` vs `const`?", "back": "`let` can be reassigned; `const` cannot."},
            {"front": "What is the DOM?", "back": "The page as objects JavaScript can read and change."},
            {"front": "`==` vs `===`?", "back": "`===` also compares type, so `'1' === 1` is false."},
            {"front": "Is JavaScript related to Java?", "back": "No — different languages with similar names."},
        ],
    },
    {
        "name": "Java",
        "aliases": ["java"],
        "look": {"colors": ["#dc2626", "#f59e0b"], "glyphs": ["class", "public", "void", "new", "extends", "main()", "JVM", "{ ; }"]},
        "notes": (
            "**Java** is a high-level, object-oriented language built to be portable: code runs "
            "on any system with a **Java Virtual Machine (JVM)**.\n\n"
            "**Main characteristics**\n"
            "- Object-oriented and class-based\n"
            "- Platform independent — “write once, run anywhere”\n"
            "- Secure and reliable\n"
            "- Used for Android apps, enterprise software and web services\n\n"
            "A program starts in a class's `main` method."
        ),
        "quiz": [
            q("What lets Java run on different operating systems?", ["HTML", "The JVM", "CSS", "A database"], "B",
              "Java compiles to bytecode that runs on the JVM, available on every major OS.", accept=["jvm", "java virtual machine"]),
            q("Where does a Java program start running?", ["`start()`", "`run()`", "`main()`", "`init()`"], "C",
              "Execution begins at `public static void main(String[] args)`.", accept=["main"]),
            q("Which concept lets a class reuse another class's code?", ["Inheritance", "Compilation", "Indentation", "Iteration"], "A",
              "With `extends`, a subclass inherits fields and methods.", accept=["inheritance"]),
            q("Which keyword makes a class inherit from another?", ["`implements`", "`extends`", "`inherits`", "`super`"], "B",
              "`class Dog extends Animal`.", accept=["extends"]),
            q("Which keyword creates a new object?", ["`create`", "`new`", "`object`", "`make`"], "B",
              "`Dog d = new Dog();`", accept=["new"]),
            q("Which of these is a primitive type?", ["`String`", "`Integer`", "`int`", "`ArrayList`"], "C",
              "`int` is primitive; `Integer` is its wrapper class.", accept=["int"]),
            q("What does the JDK have that the JRE does not?", ["The JVM", "The compiler (`javac`)", "Garbage collection", "The standard library"], "B",
              "The JDK adds development tools like `javac`.", accept=["compiler", "javac"]),
            q("Which keyword stops a variable from being changed?", ["`static`", "`final`", "`const`", "`fixed`"], "B",
              "A `final` variable can be assigned only once.", accept=["final"]),
            q("Which access modifier is visible everywhere?", ["`private`", "`protected`", "`public`", "default"], "C",
              "`public` members are accessible from any class.", accept=["public"]),
            q("What extension do compiled Java files have?", ["`.java`", "`.class`", "`.jar`", "`.exe`"], "B",
              "`javac` turns `.java` source into `.class` bytecode.", accept=[".class"]),
            q("Which keyword refers to the current object?", ["`self`", "`this`", "`me`", "`current`"], "B",
              "`this.name = name;`", accept=["this"]),
            q("Which keyword is used to implement an interface?", ["`extends`", "`implements`", "`uses`", "`interface`"], "B",
              "`class Car implements Drivable`.", accept=["implements"]),
            q("Which collection stores key–value pairs?", ["`ArrayList`", "`HashMap`", "`HashSet`", "`LinkedList`"], "B",
              "`HashMap<String, Integer>` maps keys to values.", accept=["hashmap", "map"]),
            q("What happens to objects nothing refers to any more?", ["They stay forever", "The garbage collector frees them",
                                                                     "The compiler deletes them", "You must free them manually"], "B",
              "Java's garbage collector reclaims unused memory automatically.", accept=["garbage collector", "garbage collection"]),
            q("Same method name, different parameters, same class — this is…", ["Overriding", "Overloading", "Inheritance", "Encapsulation"], "B",
              "Overloading = same name, different parameter lists.", accept=["overloading"]),
        ],
        "flashcards": [
            {"front": "What is the JVM?", "back": "Java Virtual Machine — runs Java bytecode on any OS."},
            {"front": "Four pillars of OOP?", "back": "Encapsulation, inheritance, polymorphism, abstraction."},
            {"front": "JDK vs JRE?", "back": "JDK = tools to build; JRE = what you need to run."},
            {"front": "Where does a program start?", "back": "`public static void main(String[] args)`"},
        ],
    },
    {
        "name": "SQL",
        "aliases": ["sql", "mysql", "query", "queries"],
        "look": {"colors": ["#14b8a6", "#3b82f6"], "glyphs": ["SELECT", "JOIN", "WHERE", "GROUP BY", "*", "COUNT()", "ORDER BY", "⋈"]},
        "notes": (
            "**SQL** (Structured Query Language) is used to create, read, update and delete "
            "data in relational databases.\n\n"
            "**Core commands**\n"
            "- `SELECT` — read rows\n"
            "- `INSERT` — add rows\n"
            "- `UPDATE` — change rows\n"
            "- `DELETE` — remove rows\n\n"
            "Example: `SELECT name FROM students WHERE marks > 80;`"
        ),
        "quiz": [
            q("Which command retrieves rows from a table?", ["`DELETE`", "`SELECT`", "`DROP`", "`ALTER`"], "B",
              "`SELECT` reads data from one or more tables.", accept=["select"]),
            q("Which clause filters rows?", ["`ORDER BY`", "`GROUP BY`", "`WHERE`", "`FROM`"], "C",
              "`WHERE` keeps only rows that match a condition.", accept=["where"]),
            q("Which JOIN returns only rows that match in both tables?", ["`INNER JOIN`", "`LEFT JOIN`", "`FULL JOIN`", "`CROSS JOIN`"], "A",
              "`INNER JOIN` keeps rows with a match on both sides.", accept=["inner join", "inner"]),
            q("Which command adds new rows?", ["`INSERT`", "`UPDATE`", "`ADD`", "`CREATE`"], "A",
              "`INSERT INTO students VALUES (...)`.", accept=["insert"]),
            q("Which command changes existing rows?", ["`MODIFY`", "`ALTER`", "`UPDATE`", "`CHANGE`"], "C",
              "`UPDATE students SET marks = 90 WHERE id = 1`.", accept=["update"]),
            q("Which clause sorts the results?", ["`SORT BY`", "`ORDER BY`", "`GROUP BY`", "`ARRANGE`"], "B",
              "`ORDER BY marks DESC` sorts highest first.", accept=["order by"]),
            q("Which function counts rows?", ["`SUM()`", "`COUNT()`", "`TOTAL()`", "`NUM()`"], "B",
              "`SELECT COUNT(*) FROM students`.", accept=["count"]),
            q("Which command removes a whole table?", ["`DELETE`", "`REMOVE`", "`DROP TABLE`", "`TRUNCATE ROW`"], "C",
              "`DROP TABLE` deletes the table and its structure.", accept=["drop", "drop table"]),
            q("Which clause filters groups after `GROUP BY`?", ["`WHERE`", "`HAVING`", "`FILTER`", "`LIMIT`"], "B",
              "`HAVING COUNT(*) > 5` filters groups; `WHERE` filters rows.", accept=["having"]),
            q("Which keyword removes duplicate rows from results?", ["`UNIQUE`", "`DISTINCT`", "`DIFFERENT`", "`SINGLE`"], "B",
              "`SELECT DISTINCT city FROM students`.", accept=["distinct"]),
            q("In `LIKE`, which wildcard matches any number of characters?", ["`*`", "`%`", "`?`", "`#`"], "B",
              "`name LIKE 'A%'` matches names starting with A.", accept=["%", "percent"]),
            q("What does a `LEFT JOIN` return?", ["Only matching rows", "All left rows plus matches from the right",
                                                  "All right rows only", "Every combination of rows"], "B",
              "Left rows always appear; unmatched right columns are NULL."),
            q("Which constraint uniquely identifies each row?", ["`FOREIGN KEY`", "`PRIMARY KEY`", "`CHECK`", "`DEFAULT`"], "B",
              "A primary key is unique and not null.", accept=["primary key"]),
            q("In MySQL, which clause limits how many rows come back?", ["`TOP`", "`LIMIT`", "`MAX`", "`FIRST`"], "B",
              "`SELECT * FROM students LIMIT 10`.", accept=["limit"]),
            q("How do you check for a missing value?", ["`= NULL`", "`IS NULL`", "`== NULL`", "`EMPTY()`"], "B",
              "NULL is never equal to anything, so use `IS NULL`.", accept=["is null"]),
        ],
        "flashcards": [
            {"front": "What does SQL stand for?", "back": "Structured Query Language."},
            {"front": "`WHERE` vs `HAVING`?", "back": "`WHERE` filters rows; `HAVING` filters groups."},
            {"front": "What is a primary key?", "back": "A column that uniquely identifies each row."},
            {"front": "`DELETE` vs `DROP`?", "back": "`DELETE` removes rows; `DROP` removes the whole table."},
        ],
    },
    {
        "name": "DBMS",
        "aliases": ["dbms", "database", "databases", "database management"],
        "look": {"colors": ["#22c55e", "#0ea5e9"], "glyphs": ["ACID", "1NF", "PK", "FK", "COMMIT", "tuple", "index", "ROLLBACK"]},
        "notes": (
            "A **DBMS** (Database Management System) is software that stores, organises and "
            "retrieves data. Examples: MySQL, PostgreSQL, Oracle, SQLite.\n\n"
            "**Main features**\n"
            "- Fast storage and retrieval\n"
            "- Security with users and permissions\n"
            "- Less duplicate data\n"
            "- Backup and recovery\n"
            "- Many users working safely at once\n\n"
            "Example: a college keeps student, course and result records connected in one DBMS."
        ),
        "quiz": [
            q("What is the main purpose of a DBMS?",
              ["Drawing images", "Managing and retrieving data", "Styling pages", "Editing videos"], "B",
              "A DBMS stores, organises and retrieves data efficiently."),
            q("What does normalisation reduce?", ["Speed", "Data redundancy", "Security", "Table count to one"], "B",
              "Normalisation splits data to avoid duplicates and update anomalies.", accept=["redundancy", "duplicate data", "duplication"]),
            q("What does the 'A' in ACID stand for?", ["Accuracy", "Availability", "Atomicity", "Authority"], "C",
              "Atomicity: a transaction happens completely or not at all.", accept=["atomicity"]),
            q("What is a foreign key?", ["A key that is always encrypted", "The first column of a table",
                                        "A column that refers to another table's primary key", "A backup key"], "C",
              "Foreign keys link tables together."),
            q("Which normal form removes repeating groups?", ["1NF", "2NF", "3NF", "BCNF"], "A",
              "1NF: every column holds one atomic value, no repeating groups.", accept=["1nf", "first normal form"]),
            q("What does the 'D' in ACID stand for?", ["Data", "Durability", "Distribution", "Dependency"], "B",
              "Durability: once committed, changes survive crashes.", accept=["durability"]),
            q("A row in a relational table is also called a…", ["Attribute", "Tuple", "Schema", "Domain"], "B",
              "Rows are tuples (records); columns are attributes.", accept=["tuple", "record"]),
            q("A column in a relational table is also called an…", ["Tuple", "Attribute", "Relation", "Instance"], "B",
              "Columns are attributes (fields).", accept=["attribute", "field"]),
            q("Which data model stores data in tables?", ["Hierarchical", "Network", "Relational", "Object"], "C",
              "The relational model uses tables of rows and columns.", accept=["relational"]),
            q("What is an index mainly used for?", ["Backups", "Faster lookups", "Encryption", "Deleting rows"], "B",
              "An index lets the DBMS find rows without scanning the whole table.", accept=["faster lookups", "faster search", "speed"]),
            q("Which language defines structure (CREATE, ALTER, DROP)?", ["DML", "DDL", "DCL", "TCL"], "B",
              "DDL = Data Definition Language.", accept=["ddl", "data definition language"]),
            q("Which language changes data (INSERT, UPDATE, DELETE)?", ["DDL", "DML", "DCL", "TCL"], "B",
              "DML = Data Manipulation Language.", accept=["dml", "data manipulation language"]),
            q("What does the 'I' in ACID stand for?", ["Integrity", "Isolation", "Indexing", "Identity"], "B",
              "Isolation: running transactions don't interfere with each other.", accept=["isolation"]),
            q("One student has many marks. What relationship is this?", ["One-to-one", "One-to-many", "Many-to-many", "None"], "B",
              "One student row links to many mark rows.", accept=["one to many", "one-to-many"]),
            q("What does `COMMIT` do?", ["Undoes changes", "Saves the transaction's changes permanently", "Locks a table", "Deletes a table"], "B",
              "`COMMIT` makes changes permanent; `ROLLBACK` undoes them.", accept=["save", "saves", "permanent", "permanently"]),
        ],
        "flashcards": [
            {"front": "What is a DBMS?", "back": "Software that stores, organises and retrieves data."},
            {"front": "ACID stands for?", "back": "Atomicity, Consistency, Isolation, Durability."},
            {"front": "What is a foreign key?", "back": "A column that points to a primary key in another table."},
            {"front": "Why normalise?", "back": "To remove duplicate data and avoid update anomalies."},
        ],
    },
]


# ---------------------------------------------------------------------------
# ARENA — the competitive part (/arena). Numbers here change the game.
# ---------------------------------------------------------------------------
ARENA = {
    "xp_correct": 10,              # multiple choice
    "xp_typed": 15,                # Recall (typed answers) is harder, so worth more
    "xp_wrong": -3,                # guessing should cost something
    "speed_bonus": 5,              # max extra XP for a very fast answer…
    "speed_window_seconds": 10,    # …shrinking to 0 at this many seconds
    "combo_bonus_each": 2,         # extra XP per answer in your current combo…
    "combo_bonus_max": 10,         # …up to this much
    "daily_questions": 10,
    "daily_seconds": 20,           # per question
    "duel_questions": 5,
    "duel_seconds": 15,            # per question
    "duel_stake": 20,              # XP the winner takes from the loser
    "exam_questions": 20,
    "exam_seconds_per_question": 60,
    "mistake_intervals_hours": [24, 72],  # wait before asking again after the 1st and 2nd right answer
    "mistake_clear_after": 3,             # right answers in a row to clear a mistake
    "mastery_window": 20,          # mastery % = accuracy over your last N answers in a topic
    "mastery_goal": 90,            # % needed…
    "mastery_days": 3,             # …on this many different days to count as Mastered
    "trial_questions": 3,          # secret Trial of the Guardian (see EASTER_EGG)
    "trial_seconds": 10,           # per question
}

# The game modes on the Arena page (id must stay the same; text can change).
# {curly} words are filled in from ARENA above, so the numbers always match.
ARENA_MODES = [
    {"id": "practice", "name": "Practice", "text": "Multiple choice. Earn XP and build a combo."},
    {"id": "recall", "name": "Recall", "text": "Type the answer yourself. Harder, more XP."},
    {"id": "review", "name": "Mistake Bank", "text": "Everything you got wrong, until you get it right {mistake_clear_after} times."},
    {"id": "daily", "name": "Daily Challenge", "text": "Same {daily_questions} questions for everyone today. One attempt."},
    {"id": "duel", "name": "Duel", "text": "{duel_questions} questions against a friend. Winner takes {duel_stake} XP."},
    {"id": "exam", "name": "Exam", "text": "{exam_questions} questions, one minute each, no hints. Get a grade."},
]

# Ranks by total XP, lowest first.
RANKS = [
    (0, "Rookie"),
    (100, "Learner"),
    (300, "Scholar"),
    (700, "Expert"),
    (1500, "Master"),
    (3000, "Nova Legend"),
]

# Exam grade by percentage, highest first.
GRADES = [(90, "A+"), (80, "A"), (70, "B"), (60, "C"), (50, "D"), (0, "F")]

# Badges. The id decides the rule (see game.py); name, text and glyph (1–3 characters
# shown inside the badge) are yours to change.
BADGES = [
    {"id": "first_correct", "name": "First Step", "glyph": "1", "text": "Answer your first question correctly."},
    {"id": "combo_10", "name": "Combo ×10", "glyph": "×10", "text": "10 correct answers in a row."},
    {"id": "streak_3", "name": "On a Roll", "glyph": "3d", "text": "Study 3 days in a row."},
    {"id": "streak_7", "name": "Unstoppable", "glyph": "7d", "text": "Study 7 days in a row."},
    {"id": "speed_demon", "name": "Speed Demon", "glyph": "5s", "text": "10 correct answers in under 5 seconds each."},
    {"id": "expert_50", "name": "Topic Expert", "glyph": "50", "text": "50 correct answers in one topic."},
    {"id": "master", "name": "Master", "glyph": "M", "text": "Master any topic."},
    {"id": "mistake_crusher", "name": "Mistake Crusher", "glyph": "✓", "text": "Clear 10 questions from your Mistake Bank."},
    {"id": "daily_perfect", "name": "Perfect Day", "glyph": "10", "text": "Score 10/10 in a Daily Challenge."},
    {"id": "duelist", "name": "Duelist", "glyph": "VS", "text": "Win a duel."},
    {"id": "comeback", "name": "Comeback", "glyph": "↺", "text": "Win a duel right after losing one."},
    {"id": "exam_ace", "name": "Exam Ace", "glyph": "A+", "text": "Score 90% or more in an exam."},
    # secret: shown as EASTER_EGG["secret_name"] until earned
    {"id": "guardian", "name": "Guardian", "glyph": "✦", "text": "Passed the secret Trial of the Guardian.", "secret": True},
]

# The hidden easter egg. How to find it:
#   1. Click the mask logo 5 times quickly — the Guardian wakes and drops a hint.
#   2. Type ↑ ↑ ↓ ↓ ← → ← → B A anywhere — the Guardian awakens.
#   3. Accept the trial: the hardest questions in the Arena, no mistakes allowed, once a day.
#   4. Pass it: secret "Guardian" badge + the mask turns gold everywhere.
#   Asking Nova "who guards the stars?" in chat gives the riddle.
EASTER_EGG = {
    "name": "Trial of the Guardian",
    "awaken_hint": "The Guardian stirs… ↑ ↑ ↓ ↓ ← → ← → B A",
    "awaken_lines": [
        "You found the Guardian.",
        "{trial_questions} of the hardest questions. {trial_seconds} seconds each.",
        "One mistake ends the trial. One attempt a day.",
    ],
    "accept": "Accept the trial",
    "decline": "Not yet",
    "pass": "The Guardian bows. Your mask now burns gold.",
    "fail": "The Guardian waits. Return tomorrow.",
    "already": "The Guardian has tested you today. Return tomorrow.",
    "secret_name": "???",
    "secret_text": "A secret badge. Some say the mask is watching.",
    "chat_triggers": ["who guards the stars", "who is the guardian", "nova guardian"],
    "chat_reply": (
        "**The Guardian speaks.**\n\n"
        "*Up, up to the stars. Down, down to the ground.*\n"
        "*Left, right, left, right — the Guardian turns around.*\n"
        "*Then whisper two letters: B, then A.*\n\n"
        "Use your arrow keys, anywhere in Nova."
    ),
}

# Short messages the Arena shows.
ARENA_TEXT = {
    "review_empty": "Your Mistake Bank is clear. Nothing to fix right now.",
    "review_later": "Nothing due yet. Your next mistake comes back {when}.",
    "recall_empty": "No Recall questions for this topic yet.",
    "daily_done": "You've done today's challenge. A new one starts tomorrow.",
    "nudge": "Your weakest topic is {topic} ({mastery}%). Fix it now.",
    "nudge_new": "Start with {topic} — you haven't practised it yet.",
    "explain_back": "Type the right answer once to lock it in.",
    "explain_back_tap": "Tap the right answer to lock it in.",
}


# ---------------------------------------------------------------------------
# Checks — you don't need to edit below this line.
# ---------------------------------------------------------------------------
def _look_problems(label, look):
    import re
    colors, glyphs = look.get("colors", []), look.get("glyphs", [])
    if len(colors) != 2 or not all(re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colors):
        return [f"{label} look: 'colors' needs two colours like \"#3b82f6\"."]
    if not glyphs or not all(isinstance(g, str) and 0 < len(g) <= 12 for g in glyphs):
        return [f"{label} look: 'glyphs' needs short code words (1–12 characters)."]
    return []


def validate():
    """Raise a clear error if an edit above broke the expected shape."""
    problems = _look_problems("ANY_TOPIC_LOOK", ANY_TOPIC_LOOK)
    names = [t.get("name") for t in TOPICS]
    if len(names) != len(set(names)):
        problems.append("Two topics have the same name.")
    seen_questions = set()
    for t in TOPICS:
        label = t.get("name", "<topic without a name>")
        for key in ("name", "aliases", "notes", "quiz", "flashcards", "look"):
            if key not in t:
                problems.append(f"{label}: missing '{key}'.")
        problems += _look_problems(label, t.get("look", {}))
        for i, item in enumerate(t.get("quiz", []), 1):
            where = f"{label} quiz question {i}"
            if len(item.get("options", [])) != 4:
                problems.append(f"{where}: needs exactly 4 options.")
            if item.get("answer") not in ("A", "B", "C", "D"):
                problems.append(f"{where}: answer must be \"A\", \"B\", \"C\" or \"D\".")
            if not item.get("question") or not item.get("why"):
                problems.append(f"{where}: needs a 'question' and a 'why'.")
            if item.get("question") in seen_questions:
                problems.append(f"{where}: the same question text appears twice.")
            seen_questions.add(item.get("question"))
            accept = item.get("accept", [])
            if not isinstance(accept, list) or not all(isinstance(a, str) and a.strip() for a in accept):
                problems.append(f"{where}: 'accept' must be a list of words, like accept=[\"select\"].")
        for i, card in enumerate(t.get("flashcards", []), 1):
            if not card.get("front") or not card.get("back"):
                problems.append(f"{label} flashcard {i}: needs a 'front' and a 'back'.")
    if not LEVELS:
        problems.append("LEVELS cannot be empty.")

    for key, value in ARENA.items():
        ok = all(isinstance(v, (int, float)) and v > 0 for v in value) if isinstance(value, list) \
            else isinstance(value, (int, float)) and (value != 0 or key == "xp_wrong")
        if not ok:
            problems.append(f"ARENA['{key}'] must be a number (and not 0).")
    if ARENA.get("xp_wrong", 0) > 0:
        problems.append("ARENA['xp_wrong'] should be 0 or negative.")
    if len(ARENA.get("mistake_intervals_hours", [])) != ARENA.get("mistake_clear_after", 0) - 1:
        problems.append("ARENA: mistake_intervals_hours needs one entry fewer than mistake_clear_after.")
    total_questions = sum(len(t.get("quiz", [])) for t in TOPICS)
    for key in ("daily_questions", "duel_questions", "exam_questions", "trial_questions"):
        if ARENA.get(key, 0) > total_questions:
            problems.append(f"ARENA['{key}'] is more than the {total_questions} questions available.")
    if [r[0] for r in RANKS] != sorted(r[0] for r in RANKS) or not RANKS or RANKS[0][0] != 0:
        problems.append("RANKS must start at 0 XP and go from lowest to highest.")
    if [g[0] for g in GRADES] != sorted((g[0] for g in GRADES), reverse=True) or GRADES[-1][0] != 0:
        problems.append("GRADES must go from highest to lowest and end at 0.")
    mode_ids = [m.get("id") for m in ARENA_MODES]
    if sorted(mode_ids) != sorted(["practice", "recall", "review", "daily", "duel", "exam"]):
        problems.append("ARENA_MODES ids must be: practice, recall, review, daily, duel, exam.")
    for m in ARENA_MODES:
        try:
            m.get("text", "").format(**ARENA)
        except (KeyError, IndexError, ValueError):
            problems.append(f"ARENA_MODES '{m.get('id')}': a {{word}} in the text is not in ARENA.")
    badge_ids = [b.get("id") for b in BADGES]
    if len(badge_ids) != len(set(badge_ids)) or not all(b.get("name") and b.get("text") for b in BADGES):
        problems.append("Every badge needs a unique id, a name and a text.")
    if not all(1 <= len(b.get("glyph", "")) <= 3 for b in BADGES):
        problems.append("Every badge needs a 'glyph' of 1 to 3 characters.")
    for key in ("name", "awaken_hint", "awaken_lines", "accept", "decline", "pass", "fail", "already",
                "secret_name", "secret_text", "chat_triggers", "chat_reply"):
        if not EASTER_EGG.get(key):
            problems.append(f"EASTER_EGG is missing '{key}'.")
    try:
        [line.format(**ARENA) for line in EASTER_EGG.get("awaken_lines", [])]
    except (KeyError, IndexError, ValueError):
        problems.append("EASTER_EGG awaken_lines: a {word} is not in ARENA.")
    if problems:
        raise ValueError("content.py has a mistake:\n  - " + "\n  - ".join(problems))


validate()

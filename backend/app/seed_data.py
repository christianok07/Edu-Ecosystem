"""Authored mock lecture slides for the Probability and Statistics demo."""

DEMO_MODULE = {
    "id": "probability_statistics",
    "title": "Probability and Statistics",
}

SLIDES: tuple[dict[str, object], ...] = (
    {
        "id": 1, "slide_number": 1, "concept_id": "prob_basics",
        "title": "Outcomes, Events, and Probability",
        "key_terms": ["outcome", "event", "probability", "sample space"],
        "content_md": (
            "An outcome is one possible result of a random experiment. A sample space is the set of all outcomes.\n"
            "An event is a set of outcomes, and its probability is between 0 and 1. For equally likely outcomes, "
            "P(A) = number of outcomes in A / number of outcomes in the sample space.\n"
            "Example: for a fair six-sided die, the event of rolling an even number is {2, 4, 6}, so its probability is 3/6 = 1/2."
        ),
    },
    {
        "id": 2, "slide_number": 2, "concept_id": "prob_basics",
        "title": "Probability Rules and Random Variables",
        "key_terms": ["complement", "random variable", "probability rule"],
        "content_md": (
            "The complement rule is P(not A) = 1 - P(A). For disjoint events A and B, P(A or B) = P(A) + P(B).\n"
            "A random variable X assigns a numerical value to each outcome of a random experiment. Its probability "
            "distribution describes the probabilities associated with those values.\n"
            "Example: if a fair coin is tossed twice, X can count the number of heads, with possible values 0, 1, and 2."
        ),
    },
    {
        "id": 3, "slide_number": 3, "concept_id": "pdf",
        "title": "Probability Density Functions",
        "key_terms": ["PDF", "probability density", "continuous random variable"],
        "content_md": (
            "A probability density function (PDF), written f(x), describes the density of probability for a continuous random variable.\n"
            "A valid PDF is non-negative and its total area is 1: integral from -infinity to infinity of f(x) dx = 1.\n"
            "Probabilities over intervals are areas: P(a <= X <= b) = integral from a to b of f(x) dx. A density value is not itself a point probability."
        ),
    },
    {
        "id": 4, "slide_number": 4, "concept_id": "pdf",
        "title": "PDF Example: Uniform Distribution",
        "key_terms": ["uniform distribution", "density", "interval probability"],
        "content_md": (
            "For a uniform random variable on [0, 1], the PDF is f(x) = 1 for 0 <= x <= 1 and 0 elsewhere.\n"
            "The area under this PDF is 1. For example, P(0.2 <= X <= 0.5) = integral from 0.2 to 0.5 of 1 dx = 0.3.\n"
            "This example shows why a PDF gives interval probabilities through area."
        ),
    },
    {
        "id": 5, "slide_number": 5, "concept_id": "cdf",
        "title": "Cumulative Distribution Functions",
        "key_terms": ["CDF", "cumulative probability", "distribution function"],
        "content_md": (
            "The cumulative distribution function (CDF) is F(x) = P(X <= x), the probability accumulated up to x.\n"
            "For a continuous random variable with PDF f, F(x) = integral from -infinity to x of f(t) dt. Thus the CDF accumulates the area under the PDF.\n"
            "A CDF is non-decreasing, ranges from 0 to 1, and can be used to find interval probabilities."
        ),
    },
    {
        "id": 6, "slide_number": 6, "concept_id": "cdf",
        "title": "CDF Example: Uniform Distribution",
        "key_terms": ["uniform CDF", "interval probability", "cumulative"],
        "content_md": (
            "For X uniform on [0, 1], F(x) = 0 when x < 0, F(x) = x when 0 <= x <= 1, and F(x) = 1 when x > 1.\n"
            "Using the CDF, P(0.2 < X <= 0.5) = F(0.5) - F(0.2) = 0.5 - 0.2 = 0.3.\n"
            "The result agrees with the area under the PDF between 0.2 and 0.5."
        ),
    },
    {
        "id": 7, "slide_number": 7, "concept_id": "expected_value",
        "title": "Expected Value of a Random Variable",
        "key_terms": ["expected value", "mean", "expectation"],
        "content_md": (
            "Expected value is the probability-weighted average of a random variable's possible values. For discrete X, E[X] = sum of x times P(X = x).\n"
            "For a continuous X with PDF f(x), E[X] = integral from -infinity to infinity of x f(x) dx, when the integral exists.\n"
            "Example: for X uniform on [0, 1], E[X] = integral from 0 to 1 of x dx = 1/2."
        ),
    },
    {
        "id": 8, "slide_number": 8, "concept_id": "expected_value",
        "title": "Expected Value: Discrete Example",
        "key_terms": ["weighted average", "expected value example", "Bernoulli", "CDF", "cumulative distribution function"],
        "content_md": (
            "For a Bernoulli random variable X that is 1 with probability p and 0 with probability 1 - p, E[X] = 1(p) + 0(1 - p) = p.\n"
            "For example, if a fair coin toss is coded as 1 for heads and 0 for tails, the expected value is 1/2. The CDF also connects to expected value: for a nonnegative integer-valued X, F(k) = P(X <= k) and E[X] = sum over k >= 0 of (1 - F(k)). For this Bernoulli variable, only k = 0 contributes, giving E[X] = p.\n"
            "Expected value describes the long-run average over repeated trials; it need not be a value observed on one trial."
        ),
    },
    {
        "id": 9, "slide_number": 9, "concept_id": "variance",
        "title": "Variance and Spread",
        "key_terms": ["variance", "spread", "deviation"],
        "content_md": (
            "Variance measures the expected squared distance from the expected value mu: Var(X) = E[(X - mu)^2], where mu = E[X].\n"
            "For a discrete random variable, Var(X) = sum of (x - mu)^2 P(X = x). For a continuous variable, use the corresponding integral with its PDF.\n"
            "Variance is non-negative and is measured in squared units."
        ),
    },
    {
        "id": 10, "slide_number": 10, "concept_id": "variance",
        "title": "Variance Example: Bernoulli Variable",
        "key_terms": ["Bernoulli variance", "variance example", "standard deviation"],
        "content_md": (
            "For a Bernoulli variable with success probability p, the expected value is mu = p. Its variance is Var(X) = p(1 - p).\n"
            "When p = 1/2, the variance is (1/2)(1/2) = 1/4. The standard deviation is the square root of the variance, here 1/2.\n"
            "The expected value gives the center, while variance summarizes squared spread around that center."
        ),
    },
)

# Stable demo identities and mastery states used by graph-based diagnosis.
DEMO_USERS: tuple[dict[str, str | int], ...] = (
    {"id": "alex", "name": "Alex Chen", "role": "student", "xp": 120, "mentor_opt_in": 0, "is_available": 1},
    {"id": "maya", "name": "Maya Lin", "role": "student", "xp": 300, "mentor_opt_in": 1, "is_available": 1},
    {"id": "sam", "name": "Sam Patel", "role": "student", "xp": 180, "mentor_opt_in": 1, "is_available": 1},
    {"id": "jordan", "name": "Jordan Kim", "role": "student", "xp": 90, "mentor_opt_in": 0, "is_available": 0},
    {"id": "lecturer", "name": "Dr. Taylor", "role": "lecturer", "xp": 0, "mentor_opt_in": 0, "is_available": 0},
)

# Private, repeatable classroom actors used only by the lecturer confusion simulation.
# They are hidden from the normal persona switcher and peer-matching pool.
_SIMULATED_MASTERY_PROFILES: tuple[dict[str, float], ...] = (
    {},
    {"prob_basics": 0.9},
    {"prob_basics": 0.9, "pdf": 0.9},
    {"prob_basics": 0.9, "pdf": 0.9, "cdf": 0.9, "expected_value": 0.9},
)
DEMO_CLASSROOM_STUDENTS: tuple[dict[str, object], ...] = tuple(
    {
        "id": f"classroom_demo_{number:02d}",
        "name": f"Classroom simulation participant {number:02d}",
        "role": "student",
        "xp": 0,
        "mentor_opt_in": 0,
        "is_available": 0,
        "mastery": _SIMULATED_MASTERY_PROFILES[(number - 1) % len(_SIMULATED_MASTERY_PROFILES)],
    }
    for number in range(1, 21)
)

DEMO_MASTERY: dict[str, dict[str, float]] = {
    "alex": {"prob_basics": 0.92, "pdf": 0.55, "cdf": 0.2, "expected_value": 0.48},
    "maya": {"prob_basics": 0.95, "pdf": 0.9, "cdf": 0.72, "expected_value": 0.9, "variance": 0.84},
    "sam": {"prob_basics": 0.7, "pdf": 0.83, "cdf": 0.3, "expected_value": 0.6, "variance": 0.4},
    "jordan": {"prob_basics": 0.55, "pdf": 0.3, "cdf": 0.2, "expected_value": 0.25, "variance": 0.1},
}

DEMO_CONFUSION_EVENTS: tuple[dict[str, object], ...] = (
    {"event_key": "seed-01", "user_id": "alex", "slide_id": 8, "concept_id": "expected_value", "highlighted_term": "density"},
    {"event_key": "seed-02", "user_id": "maya", "slide_id": 5, "concept_id": "cdf", "highlighted_term": "cumulative probability"},
    {"event_key": "seed-03", "user_id": "sam", "slide_id": 10, "concept_id": "variance", "highlighted_term": "variance"},
    {"event_key": "seed-04", "user_id": "jordan", "slide_id": 1, "concept_id": "prob_basics", "highlighted_term": "sample space"},
    {"event_key": "seed-05", "user_id": "maya", "slide_id": 9, "concept_id": "variance", "highlighted_term": "spread"},
)

_ASSESSMENT_QUESTIONS: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("prob_basics", "What is a sample space?", ("All possible outcomes", "One event", "A probability value"), 0),
    ("prob_basics", "For equally likely outcomes, how is P(A) calculated?", ("Outcomes in A divided by all outcomes", "All outcomes divided by outcomes in A", "1 minus the number of outcomes"), 0),
    ("prob_basics", "What is the probability of an impossible event?", ("0", "0.5", "1"), 0),
    ("prob_basics", "If P(A)=0.3, what is P(not A)?", ("0.7", "0.3", "1.3"), 0),
    ("prob_basics", "A random variable assigns what to outcomes?", ("Numerical values", "Slide numbers", "Densities only"), 0),
    ("pdf", "What does a PDF describe for a continuous variable?", ("Probability density", "A single point probability", "Only the expected value"), 0),
    ("pdf", "What is the total area under a valid PDF?", ("1", "0", "It depends on the units"), 0),
    ("pdf", "How is P(a <= X <= b) found from a PDF?", ("Area/integral from a to b", "The height f(a)", "The value of b-a only"), 0),
    ("pdf", "For a uniform variable on [0,1], what is f(x) inside the interval?", ("1", "x", "0"), 0),
    ("pdf", "For X uniform on [0,1], what is P(0.2 <= X <= 0.5)?", ("0.3", "0.7", "1"), 0),
    ("cdf", "What does F(x) represent?", ("P(X <= x)", "P(X = x) for every continuous X", "The PDF height at x"), 0),
    ("cdf", "For a continuous variable, how does the CDF relate to the PDF?", ("It accumulates the PDF area", "It differentiates every probability", "It is always the same as the PDF"), 0),
    ("cdf", "A CDF is always what with increasing x?", ("Non-decreasing", "Strictly decreasing", "Constant at 0.5"), 0),
    ("cdf", "How do you find P(a < X <= b) using a CDF?", ("F(b)-F(a)", "F(a)+F(b)", "F(a)F(b)"), 0),
    ("cdf", "For X uniform on [0,1], what is F(0.4)?", ("0.4", "1", "0"), 0),
    ("expected_value", "What is expected value for a discrete random variable?", ("Probability-weighted average", "Largest possible value", "Variance squared"), 0),
    ("expected_value", "Which expression gives discrete E[X]?", ("sum x P(X=x)", "sum (x-mu)^2", "P(X<=x)"), 0),
    ("expected_value", "For a continuous X with PDF f, what is E[X]?", ("integral x f(x) dx", "integral f(x)^2 dx", "f(E[X])"), 0),
    ("expected_value", "For X uniform on [0,1], what is E[X]?", ("1/2", "1", "0"), 0),
    ("expected_value", "For a Bernoulli variable taking 1 with probability p, what is E[X]?", ("p", "1-p", "p(1-p)"), 0),
    ("variance", "What does variance measure?", ("Expected squared distance from the mean", "The largest possible outcome", "Probability accumulated to x"), 0),
    ("variance", "Which expression defines variance?", ("E[(X-mu)^2]", "E[X]^2 only", "P(X<=mu)"), 0),
    ("variance", "Variance is measured in what units?", ("Squared units", "The original units", "No units in all cases"), 0),
    ("variance", "For a Bernoulli variable, what is Var(X)?", ("p(1-p)", "p", "1-p"), 0),
    ("variance", "If p=1/2 for a Bernoulli variable, what is its variance?", ("1/4", "1/2", "1"), 0),
)

def _build_assessment(index: int, item: tuple[str, str, tuple[str, ...], int]) -> dict[str, object]:
    concept_id, question, options, correct_index = item
    rotation = index % len(options)
    rotated_options = options[rotation:] + options[:rotation]
    return {
        "id": index,
        "concept_id": concept_id,
        "question": question,
        "options": list(rotated_options),
        "correct_index": (correct_index - rotation) % len(options),
    }


ASSESSMENTS: tuple[dict[str, object], ...] = tuple(
    _build_assessment(index, item)
    for index, item in enumerate(_ASSESSMENT_QUESTIONS, start=1)
)

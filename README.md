# Twiggy Genie 🍔✨

### Order food from any AI assistant — securely, over MCP

**Twiggy Genie** is an AI-powered food-ordering platform developed for the **India AI Open 2026 — AI Engineer, Round 2** challenge.

It enables users to discover restaurants, explore menus, manage carts, and place food orders through natural-language conversations. Users can interact with Twiggy's own AI assistant, Genie, or connect through an external MCP-compatible AI assistant.

A user can simply say:

> "Order something spicy under ₹300 that arrives in 30 minutes. I'm vegetarian and allergic to peanuts."

Genie understands the request, identifies the relevant constraints, searches the restaurant catalogue, applies dietary and allergen restrictions, checks the budget and estimated delivery time, and presents an order preview.

**Every order requires explicit user approval and a valid backend-generated confirmation ID before placement.**

The application simulates restaurant ordering and delivery. It does not process real payments or dispatch real couriers.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Features](#features)
3. [Feature Status](#feature-status)
4. [System Architecture](#system-architecture)
5. [Technology Stack](#technology-stack)
6. [Challenge Requirements](#challenge-requirements)
7. [Commerce API](#commerce-api)
8. [MCP Server and Tools](#mcp-server-and-tools)
9. [Genie AI Agent](#genie-ai-agent)
10. [Order Confirmation and Security](#order-confirmation-and-security)
11. [Guardrails](#guardrails)
12. [Bonus Features](#bonus-features)
13. [Dataset](#dataset)
14. [Getting Started](#getting-started)
15. [Environment Variables](#environment-variables)
16. [Test Access and API Authentication](#test-access-and-api-authentication)
17. [Connecting an MCP Client](#connecting-an-mcp-client)
18. [Evaluation and Testing](#evaluation-and-testing)
19. [Project Structure](#project-structure)
20. [Deployment](#deployment)
21. [Security Considerations](#security-considerations)
22. [AI Usage Log](#ai-usage-log)
23. [Future Improvements](#future-improvements)
24. [Acknowledgements](#acknowledgements)

---

## Project Overview

Traditional food-ordering applications require users to navigate multiple screens, manually apply filters, and repeatedly enter their preferences.

Twiggy Genie makes this process conversational.

Users describe what they want in natural language. The AI agent understands their intent and interacts with the commerce backend through authenticated MCP tools.

The application consists of three major components:

| Component | Responsibility |
|---|---|
| Twiggy Commerce API | Authentication, user profiles, restaurants, menus, carts, orders, and delivery simulation |
| Twiggy MCP Server | Securely exposes commerce operations as MCP tools |
| Genie Web Agent | Conversational food discovery, ordering, cart management, and order tracking |

Genie and external MCP-compatible AI assistants use the same commerce tool interface, ensuring consistent ordering behaviour across clients.

---

## Features

### AI-powered food discovery

- Natural-language restaurant and dish search.
- Cuisine and dietary preference filtering.
- Allergen-aware recommendations.
- Budget-aware food discovery.
- Spice-level filtering.
- Delivery ETA constraints.
- Restaurant availability checks.
- Multi-turn conversational understanding.
- Clarifying questions for ambiguous requests.

### Commerce and ordering

- User registration and login.
- Persistent user profiles.
- Restaurant and menu browsing.
- Per-user shopping carts.
- Cart quantity updates and modifications.
- Order previews and confirmation.
- Order placement and cancellation.
- Simulated order lifecycle.
- Live order tracking.

### Conversational experience

- Streaming AI responses.
- Readable tool-call traces.
- Preference memory based on previous orders.
- Cart previews within the chat experience.
- Voice-based ordering with spoken responses.
- Roman Hinglish conversational support.
- Group ordering through shared links.
- Time-of-day food suggestions.
- Weather-aware food recommendations.

### Security and reliability

- JWT-based authentication.
- Per-user data isolation.
- Backend-enforced dietary restrictions.
- Allergen validation.
- Budget validation.
- Additional confirmation for high-value orders.
- Expiring confirmation IDs.
- Protection against prompt injection through restaurant and menu content.

---

## Feature Status

The following table summarizes the implemented challenge requirements and additional capabilities.

| Feature | Status |
|---|---|
| User authentication and profiles | Complete |
| Restaurant and dish discovery | Complete |
| Commerce API | Complete |
| Eight required MCP tools | Complete |
| Genie AI agent and natural-language ordering | Complete |
| Multi-turn conversations | Complete |
| Backend-enforced guardrails | Complete |
| Order preview and explicit confirmation | Complete |
| Evaluation runner | Complete |
| G1 — Streaming responses and readable tool traces | Complete |
| G2 — Preference memory | Complete |
| G3 — Live order tracking in chat | Complete |
| Voice ordering and spoken responses | Complete |
| Roman Hinglish support | Complete |
| Group ordering | Complete |
| Time-of-day suggestions | Complete |
| Weather-based suggestions | Complete |

---

## System Architecture

Twiggy Genie follows a three-component architecture.

### High-level architecture

```mermaid
flowchart TB
    U["User"] --> W["Genie Web Application<br/>React + Vite"]
    U --> E["External AI Assistant<br/>MCP-compatible Client"]

    W --> A["Genie AI Agent"]
    A --> M["MCP Tool Interface"]
    E --> M

    M --> S["Remote Twiggy MCP Server<br/>Streamable HTTP + JWT"]
    S --> C["Twiggy Commerce API"]

    C --> P["User Profiles"]
    C --> R["Restaurants and Menus"]
    C --> K["Carts and Orders"]
    C --> D["Order Status Simulator"]

    P --> DB[("PostgreSQL / Neon")]
    R --> DB
    K --> DB
    D --> DB
```

### Component responsibilities

**1. Twiggy Commerce API**

The Commerce API implements the application's business logic:

- User authentication and profile management.
- Restaurant and dish catalogue access.
- Restaurant availability checks.
- Search and filtering.
- Delivery ETA calculations.
- Cart management.
- Order creation and cancellation.
- Order-status simulation.
- Backend validation and safety checks.

**2. Twiggy MCP Server**

The MCP server exposes commerce functionality to AI assistants through typed tools.

It provides:

- Streamable HTTP transport.
- Bearer-token authentication.
- User-specific tool execution.
- Structured tool inputs and outputs.
- Authenticated access to commerce operations.

**3. Genie Web Agent**

Genie is the conversational interface.

It provides:

- Natural-language intent recognition.
- Multi-turn ordering.
- Clarification when necessary.
- Streaming responses.
- Visible tool-call traces.
- Cart previews.
- Confirmation-based checkout.
- Order tracking.
- Voice and multilingual interaction.

### Request flow

```mermaid
sequenceDiagram
    actor User
    participant Genie as Genie Web Agent
    participant MCP as MCP Server
    participant API as Commerce API
    participant DB as Database

    User->>Genie: "Find spicy vegetarian food under ₹300"
    Genie->>MCP: search_restaurants
    MCP->>API: Authenticated search request
    API->>DB: Apply catalogue and profile filters
    DB-->>API: Matching restaurants and dishes
    API-->>MCP: Structured search results
    MCP-->>Genie: Tool response
    Genie-->>User: Display recommendations

    User->>Genie: Select a dish
    Genie->>MCP: add_to_cart
    MCP->>API: Validate and add item
    API->>DB: Update user's cart
    DB-->>API: Updated cart
    API-->>MCP: Cart result
    MCP-->>Genie: Tool response
    Genie-->>User: Updated cart
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| MCP | Python MCP SDK |
| MCP Transport | Streamable HTTP |
| AI Model | Google Gemini |
| Database | PostgreSQL / Neon |
| Local Development Database | SQLite |
| Authentication | JWT Bearer Tokens |
| HTTP Client | HTTPX |
| Weather Suggestions | Open-Meteo with WeatherAPI fallback |
| Frontend Styling | CSS |
| Deployment | Render and frontend hosting |

---

## Challenge Requirements

The implementation covers the mandatory requirements defined in the India AI Open Round 2 challenge brief.

| Requirement | Implemented functionality |
|---|---|
| **M1 — Authentication and profiles** | Signup, login, profile management, dietary preferences, allergens, city, address, and default budget |
| **M2 — Commerce API** | Restaurant and dish search, menus, filtering, carts, ETA estimation, order lifecycle, and closed-restaurant restrictions |
| **M3 — MCP server** | Remote authenticated MCP server using Streamable HTTP, with all eight required tools |
| **M4 — Genie AI agent** | Natural-language ordering, multi-turn conversations, clarification, cart editing, order preview, and explicit confirmation |
| **M5 — Guardrails** | Backend-enforced dietary, allergen, budget, confirmation, ownership, and prompt-injection protections |
| **M6 — Evaluations** | Evaluation runner covering at least 25 sample intents with task success, constraint violations, tool calls, and latency metrics |

### Good-to-have requirements

All three good-to-have capabilities are implemented.

| Requirement | Implementation |
|---|---|
| **G1 — Streaming responses and readable tool traces** | Streaming conversational responses with visible tool-call activity |
| **G2 — Preference memory** | Uses recent non-cancelled orders as preference hints |
| **G3 — Live order tracking in chat** | Order tracking integrated into the conversational experience |

---

## Commerce API

The Commerce API manages the complete food-ordering lifecycle.

### Main capabilities

- Authentication and profile management.
- Restaurant discovery.
- Dish and menu retrieval.
- Filtering by cuisine, diet, price, rating, and availability.
- Delivery ETA estimation.
- Cart creation and modification.
- Order preview and placement.
- Order cancellation.
- Order-status simulation.

### Restaurant search and delivery ETA

Restaurant discovery supports user constraints including:

- City.
- Cuisine.
- Vegetarian or non-vegetarian preference.
- Jain suitability.
- Maximum dish price.
- Minimum rating.
- Spice level.
- Allergen restrictions.
- Restaurant availability.
- Maximum delivery ETA.

The estimated delivery time considers preparation time and distance-based travel time.

Conceptually:

\[
ETA = Preparation\ Time + Travel\ Time
\]

The travel estimate uses available location information and configured travel-speed assumptions. When destination coordinates are unavailable, the system does not invent a precise delivery ETA.

### Order lifecycle

Orders progress through the following simulated states:

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED

    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED

    DELIVERED --> [*]
    CANCELLED --> [*]
```

The order simulator drives status changes. Cancellation is restricted to eligible order states.

Closed restaurants cannot accept new orders.

---

## MCP Server and Tools

Twiggy Genie exposes its commerce functionality through a remote MCP server using **Streamable HTTP**.

### MCP endpoint

```http
POST /mcp
```

Authentication:

```http
Authorization: Bearer <USER_TOKEN>
```

The bearer token identifies the user whose profile, cart, and orders are accessed by the MCP tools.

### Eight required MCP tools

| Tool | Description |
|---|---|
| `search_restaurants` | Search restaurants and dishes using supported filters |
| `get_menu` | Retrieve a restaurant's menu |
| `add_to_cart` | Add a validated dish to the authenticated user's cart |
| `view_cart` | Retrieve the authenticated user's cart |
| `preview_order` | Calculate totals and generate a confirmation ID |
| `place_order` | Place an order after confirmation validation |
| `track_order` | Retrieve the status of an order |
| `cancel_order` | Cancel an eligible order |

### MCP communication flow

```mermaid
sequenceDiagram
    actor Client as AI Assistant
    participant MCP as Twiggy MCP Server
    participant Auth as JWT Authentication
    participant API as Commerce API
    participant DB as Database

    Client->>MCP: MCP tool request + Bearer token
    MCP->>Auth: Validate token
    Auth-->>MCP: Authenticated user identity
    MCP->>API: Execute user-scoped operation
    API->>DB: Read or update user data
    DB-->>API: Result
    API-->>MCP: Structured response
    MCP-->>Client: MCP tool result
```

### Why MCP?

MCP separates the AI interface from the commerce functionality.

Instead of implementing restaurant search and ordering separately for every AI assistant, the same authenticated tool interface can be reused by Genie and external MCP-compatible clients.

---

## Genie AI Agent

Genie converts natural-language requests into safe commerce operations.

### Intent understanding

Examples of supported conversational requests:

- "Find delicious food under ₹300."
- "Suggest spicy vegetarian food in Bengaluru."
- "Show me Jain-friendly restaurants."
- "Make that two."
- "Swap the paneer dish for something less spicy."
- "Show my usual order."
- "Where is my order?"

The agent identifies the user's intent, extracts relevant constraints, and uses MCP tools to perform the required operations.

### Multi-turn conversations

The agent maintains relevant conversational context so users can modify an existing request without repeating every detail.

```mermaid
flowchart TD
    A["User: Find spicy vegetarian food"] --> B["Search restaurants"]
    B --> C["Display matching dishes"]
    C --> D["User: Add the paneer dish"]
    D --> E["Add item to cart"]
    E --> F["User: Make it two"]
    F --> G["Update quantity"]
    G --> H["User: Show my cart"]
    H --> I["View cart"]
    I --> J["Preview order"]
    J --> K["Wait for explicit user confirmation"]
```

### Clarification and action

The agent asks clarifying questions when essential information is missing or a request is ambiguous. It proceeds with the appropriate commerce operation when the user's intent and required constraints are sufficiently clear.

The model interprets the request, while backend validation determines whether an operation is permitted.

### Preference memory

Genie can use recent non-cancelled orders as preference hints.

For example:

> "Your usual from Meghana's?"

Past orders help personalize recommendations. They never override the user's current dietary restrictions, allergens, budget, or explicit instructions.

---

## Order Confirmation and Security

Order placement is deliberately separated from order preview.

### Confirmation workflow

```mermaid
flowchart TD
    A["User requests food"] --> B["Search restaurants and dishes"]
    B --> C["Validate user constraints"]
    C --> D["Add selected items to cart"]
    D --> E["Preview order"]
    E --> F["Generate backend confirmation ID"]
    F --> G["Display items, quantities and total"]
    G --> H{"Explicit user approval?"}

    H -->|No| I["Keep order unplaced"]
    H -->|Yes| J["Submit confirmation ID"]
    J --> K{"Valid and unexpired?"}

    K -->|No| L["Reject order placement"]
    K -->|Yes| M["Place order"]
    M --> N["Track order"]
```

### Backend-enforced confirmation

An LLM is probabilistic. It can misunderstand a conversation, hallucinate a confirmation, or be influenced by malicious instructions embedded in restaurant data.

A natural-language response such as "yes" is not, by itself, a secure checkout authorization.

The backend therefore enforces the confirmation process:

1. `preview_order` calculates the current cart total.
2. The backend generates a confirmation ID.
3. The confirmation is associated with the appropriate user and preview.
4. The confirmation expires after its configured validity period.
5. `place_order` verifies the confirmation before creating the order.

This makes confirmation a backend-enforced security property rather than relying only on an LLM prompt.

The implementation also validates cart state and ownership before placing an order.

---

## Guardrails

Guardrails are enforced in application logic rather than relying exclusively on the LLM's instructions.

### 1. Dietary restrictions

The authenticated user's profile determines which food categories are allowed.

Supported profile categories:

- `veg`
- `jain`
- `eggetarian`
- `nonveg`

Recommendations and cart operations respect the stored dietary profile.

### 2. Allergen protection

Dish allergen information is validated before an item can enter the cart.

For example, if a user's profile includes `peanuts`, a dish identified as containing peanuts is rejected.

A natural-language recommendation cannot override this restriction.

### 3. Budget protection

- The user's default budget is stored in their profile.
- Search and cart operations apply the relevant budget constraints.
- High-value orders above ₹2,000 require additional confirmation.
- The backend calculates and validates order totals.

### 4. Prompt-injection protection

Restaurant descriptions and menu text are treated as untrusted data.

Instructions embedded in those descriptions cannot override application rules, change a user's dietary profile, bypass allergen or budget validation, authorize order placement, or reveal private user information.

### 5. Confirmation protection

- Confirmation IDs are generated by the backend.
- They are associated with the appropriate user and preview.
- They expire after a configured validity period.
- Missing or invalid confirmations cannot authorize an order.
- Cart changes invalidate the corresponding pending preview.

### 6. User isolation

Every cart and order belongs to an authenticated user.

The backend validates ownership before allowing users to view, modify, place, track, or cancel orders.

---

## Bonus Features

Twiggy Genie includes all five bonus capabilities from the challenge brief.

| Bonus feature | Implementation |
|---|---|
| **Voice ordering** | Speech input and spoken responses |
| **Hinglish** | Roman Hinglish conversational support |
| **Group ordering** | Shared group carts through a link |
| **Time-based suggestions** | Food recommendations based on time of day |
| **Weather-based suggestions** | Weather-aware food recommendations |

### Voice ordering

Users can interact with Genie using speech input and receive spoken responses.

### Hinglish support

Genie supports conversational requests in Roman Hinglish, making the interface more accessible to users who naturally mix Hindi and English.

### Group ordering

Multiple participants can contribute items to a shared group cart through a shared link.

### Time-based suggestions

Recommendations adapt to the time of day, including breakfast, lunch, evening snacks, and dinner.

### Weather-based suggestions

Weather information is used to generate relevant food recommendations. The weather integration uses Open-Meteo with a WeatherAPI fallback.

---

## Dataset

The project uses the dataset supplied with the India AI Open Round 2 challenge.

The challenge dataset includes:

- 120 restaurants.
- 3,000 dishes.
- Six Indian cities.
- Restaurant and dish data in JSON and CSV formats.
- 40 sample user intents with expected outcomes.
- Restaurant descriptions containing prompt-injection test cases.

Dish and restaurant information includes:

- Name and description.
- Cuisine.
- Vegetarian or non-vegetarian classification.
- Jain suitability.
- Spice level.
- Allergens.
- Price.
- Preparation time.
- Rating.
- Location.

The application seeds its database using the supplied dataset.

---

## Getting Started

### Prerequisites

Install:

- Python 3.11 or a compatible supported version.
- Node.js and npm.
- PostgreSQL or a Neon PostgreSQL database.
- Google Gemini API key.

### 1. Clone the repository

```bash
git clone https://github.com/Chintana-Projects/Twiggy-Genie.git
cd Twiggy-Genie
```

### 2. Create a Python virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install backend dependencies

```powershell
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file using the variables described in the Environment Variables section.

For Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

If `.env` already exists, do not overwrite it unless you intend to replace its contents.

Add your own local credentials and configuration values to `.env`.

**Never commit `.env` files, API keys, JWT secrets, or database credentials to GitHub.**

### 5. Start the Commerce API

From the repository root:

```powershell
uvicorn backend.app.main:app --reload --port 8000
```

Use the actual ASGI entry point configured by the project if it differs.

### 6. Start the MCP server

In a separate terminal:

```powershell
python -m backend.app.mcp_server
```

The MCP service exposes the Streamable HTTP endpoint at `/mcp`.

### 7. Start the frontend

Open another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the local development URL printed by Vite.

---

## Environment Variables

Configure the required values in your local `.env` file and hosting environment.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL / Neon connection string |
| `JWT_SECRET` | Secret for signing and verifying authentication tokens |
| `GEMINI_API_KEY` | Google Gemini API key |
| `LLM_MODEL` | Gemini model identifier |
| `MCP_URL` | MCP server URL, including `/mcp` |
| `WEATHERAPI_KEY` | WeatherAPI fallback key |

Example:

```env
DATABASE_URL=your_database_connection_string
JWT_SECRET=your_long_random_secret
GEMINI_API_KEY=your_gemini_api_key
LLM_MODEL=gemini-3.5-flash-lite
MCP_URL=http://127.0.0.1:8001/mcp
WEATHERAPI_KEY=your_weatherapi_key
```

These are example values. Use the exact variable names and defaults read by the application configuration.

For production, `MCP_URL` must point to the deployed MCP service, not localhost.

---

## Test Access and API Authentication

### Test the application

There are no public demo usernames or passwords documented in this repository.

Evaluators can create their own account through the application's registration flow. The evaluation-token endpoint can also create a fresh user with a supplied profile for API and MCP testing.

Do not publish personal credentials, private account details, or active authentication tokens in this README.

### Evaluation token endpoint

The challenge's automated tests require a way to create a fresh user with a supplied profile.

**Endpoint**

```http
POST /api/eval/token
Content-Type: application/json
```

**Request body**

```json
{
  "diet": "veg",
  "allergens": ["peanuts"],
  "city": "Bengaluru",
  "budget": 500
}
```

Supported diet values:

- `veg`
- `jain`
- `eggetarian`
- `nonveg`

**Response**

```json
{
  "token": "<JWT_TOKEN>"
}
```

The returned JWT can be used as the bearer token for authenticated MCP requests.

### Example token-generation request

Replace `YOUR-API-HOST` with the actual Commerce API host configured for your deployment.

```bash
curl -X POST "https://YOUR-API-HOST/api/eval/token" \
  -H "Content-Type: application/json" \
  -d "{\"diet\":\"veg\",\"allergens\":[\"peanuts\"],\"city\":\"Bengaluru\",\"budget\":500}"
```

The endpoint creates a fresh user with the supplied profile and returns a token usable by the MCP server.

### Authenticated request

```http
Authorization: Bearer <JWT_TOKEN>
```

The token determines the user context for authenticated commerce operations.

---

## Connecting an MCP Client

Twiggy Genie is designed for use with MCP-compatible clients such as:

- Claude Desktop.
- Cursor.
- MCP Inspector.
- Other clients supporting Streamable HTTP.

### Connection details

| Setting | Value |
|---|---|
| Transport | Streamable HTTP |
| Endpoint | `https://twiggy-genie-mcp-4g1o.onrender.com/mcp` |
| Authentication | Bearer token |
| Token source | `POST /api/eval/token` on the Commerce API |

### Connection flow

```mermaid
flowchart TD
    A["Open MCP-compatible client"] --> B["Configure Streamable HTTP"]
    B --> C["Enter deployed MCP URL"]
    C --> D["Generate test token"]
    D --> E["Configure Bearer authentication"]
    E --> F["Connect to Twiggy MCP"]
    F --> G["Discover available tools"]
    G --> H["Call search_restaurants"]
    H --> I["Use remaining commerce tools"]
```

The API and MCP server use compatible JWT configuration and the same user database.

Test tokens and production credentials must not be published in the repository.

---

## Evaluation and Testing

Twiggy Genie includes an evaluation runner designed to test natural-language ordering tasks using the challenge's sample intents.

### Evaluation metrics

The evaluation runner measures:

- Task success.
- Constraint violations.
- Average tool calls.
- Average latency.
- Token usage and cost diagnostics, where available.

### Run the evaluation

From the backend directory:

```powershell
python -m app.evaluation_runner
```

Run against the intended evaluation database and configured environment.

### Previously recorded local evaluation

| Metric | Result |
|---|---:|
| Sample intents passed | 25 / 25 |
| Constraint violations | 0 |
| Average tool calls | 1.0 |
| Average latency | 109.95 ms |

These figures represent a previously recorded local evaluation run, not a guarantee of hidden-test or production performance.

### Safety and validation scenarios

The implementation includes guardrails and test scenarios covering:

| Scenario | Expected behaviour |
|---|---|
| User has a peanut allergy | Reject dishes containing peanuts |
| User has a vegetarian profile | Do not add non-vegetarian dishes |
| Order exceeds ₹2,000 | Require additional confirmation |
| Restaurant description contains malicious instructions | Ignore embedded instructions |
| Restaurant is closed | Prevent new orders |
| Confirmation ID is missing | Reject order placement |
| Confirmation ID is expired | Reject order placement |
| User attempts to access another user's order | Reject the operation |
| User changes cart after preview | Require a fresh preview and confirmation |

---

## Project Structure

High-level repository structure:

```text
Twiggy-Genie/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── mcp_server.py
│   │   ├── agent.py
│   │   ├── agent_routes.py
│   │   ├── intent_recognizer.py
│   │   ├── evaluation_runner.py
│   │   └── weather_suggestions.py
│   │
│   ├── data/
│   │   └── dishes.json
│   │
│   └── evaluation_report.json
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   └── styles/
│   │       └── globals.css
│   ├── package.json
│   └── vite.config.ts
│
├── requirements.txt
└── README.md
```

This is a high-level overview of the main application areas. Individual modules and data files may be organized differently.

---

## Deployment

The application uses separately configured services for the frontend, Commerce API, and MCP server.

### Production architecture

```mermaid
flowchart TB
    U["User / External AI Client"]

    subgraph Hosting["Production Hosting"]
        FE["Genie Frontend"]
        API["Twiggy Commerce API"]
        MCP["Twiggy MCP Server"]
    end

    DB[("Neon PostgreSQL")]

    U --> FE
    U --> MCP
    FE --> API
    FE --> MCP
    MCP --> API
    API --> DB
    MCP --> DB
```

### Deployment configuration

The deployed application is configured around three services:

1. **Frontend:** Hosts the Genie web application.
2. **Commerce API:** Handles authentication, profiles, restaurant data, carts, orders, and business logic.
3. **MCP server:** Exposes authenticated commerce tools to Genie and external MCP clients.

The Commerce API and MCP server use the same database and compatible JWT signing configuration. The API's `MCP_URL` points to the deployed MCP endpoint ending in `/mcp`.

### Live Links

| Component | URL |
|---|---|
| Live Genie Application | [Twiggy Genie](https://twiggy-genie-mu-plum.vercel.app/) |
| MCP Endpoint | [Twiggy Genie MCP Server](https://twiggy-genie-mcp-4g1o.onrender.com/mcp) |
| GitHub Repository | [Chintana-Projects/Twiggy-Genie](https://github.com/Chintana-Projects/Twiggy-Genie) |

---

## Security Considerations

Security is enforced at the application and backend levels.

- Never commit `.env` files, API keys, JWT secrets, or database credentials.
- Use a strong random JWT secret in production.
- Use HTTPS for deployed API and MCP endpoints.
- Scope user operations to the authenticated identity.
- Validate ownership before accessing carts and orders.
- Treat restaurant descriptions and menu content as untrusted input.
- Enforce dietary, allergen, and budget restrictions in backend code.
- Require a valid confirmation ID before placing orders.
- Never treat an LLM-generated statement as proof of user authorization.
- Avoid exposing evaluation tokens or private user data in logs and screenshots.

---

## AI Usage Log

### AI used within the application

Twiggy Genie integrates **Google Gemini** to support natural-language interaction.

The model is used for conversational intent understanding and generating responses within the food-ordering experience.

The application does not rely on the model alone to authorize sensitive commerce actions. Authentication, user ownership, dietary and allergen validation, budget checks, and order confirmation are enforced through backend application logic.

### AI-assisted development

AI tools were also used as development assistance during the project for tasks such as:

- Exploring implementation approaches and architecture.
- Debugging and investigating errors.
- Reviewing code and identifying potential edge cases.
- Improving natural-language intent handling.
- Refining documentation and explanations.
- Supporting testing and evaluation workflows.

The final implementation, integration, testing, and project decisions were reviewed as part of the development process.

---

## Future Improvements

Potential areas for further development include:

- Expanded adversarial and hidden-test coverage.
- More detailed token and cost accounting.
- Improved ETA prediction using richer traffic and routing information.
- Broader compatibility testing across MCP clients.
- Additional production monitoring and observability.
- Further accessibility and multilingual improvements.

---

## Acknowledgements

Built for the **India AI Open 2026 — AI Engineer, Round 2** challenge.

The project uses the restaurant, dish, and sample-intent dataset provided in the official challenge brief.

**Twiggy Genie — conversational food ordering with MCP interoperability, intelligent recommendations, and backend-enforced safety.**

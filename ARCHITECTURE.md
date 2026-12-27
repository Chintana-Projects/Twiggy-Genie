# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie is an AI-powered food ordering platform that allows users to discover restaurants, explore menus, manage carts, place orders, and track deliveries using natural-language conversations.

The system combines a React frontend, a FastAPI backend, an AI-powered Genie agent, and a remote Model Context Protocol (MCP) server.

The architecture separates the user interface, AI orchestration, business logic, and tool execution. This allows the Genie agent to interact with the commerce system through authenticated MCP tools rather than directly manipulating application data.

### Core architectural principles

- **Separation of concerns:** Frontend, backend, AI orchestration, and MCP tool execution have distinct responsibilities.
- **Authentication and authorization:** User-specific operations are protected using JWT authentication and ownership checks.
- **Explicit user consent:** An order is placed only after the user reviews the order preview and confirms it.
- **Constraint enforcement:** Dietary restrictions, allergens, budgets, and order rules are enforced by backend logic.
- **Tool-based AI interaction:** The AI agent uses structured tools to interact with the commerce system.
- **Extensibility:** Additional recommendation capabilities and conversational features can be integrated without redesigning the core commerce flow.

---

## 2. High-Level System Architecture

The system consists of five major layers:

1. **Presentation Layer:** React frontend for authentication, restaurant discovery, conversations, cart management, and order tracking.
2. **AI Orchestration Layer:** Genie agent that interprets user messages, manages conversation context, and decides which tools to invoke.
3. **Commerce API Layer:** FastAPI services responsible for business logic, validation, and order management.
4. **MCP Integration Layer:** Remote authenticated MCP server exposing commerce capabilities as tools.
5. **Data and External Services Layer:** Database, AI model provider, geocoding, and weather services.

```mermaid
flowchart TB
    U[User]

    subgraph Frontend["Presentation Layer"]
        UI[React 19 + TypeScript]
        CHAT[Conversational Genie Interface]
        DISC[Restaurant Discovery and Menus]
        CART[Cart and Order Interface]
        TRACK[Order Tracking Interface]
    end

    subgraph AI["AI Orchestration Layer"]
        AGENT[Genie AI Agent]
        INTENT[Intent Recognition]
        CONTEXT[Conversation and Preference Context]
        GEMINI[Gemini Language Model]
    end

    subgraph Backend["Commerce API Layer"]
        API[FastAPI Backend]
        AUTH[Authentication and Profiles]
        REST[Restaurant and Menu Services]
        ORDER[Cart and Order Services]
        GUARD[Business Rules and Guardrails]
        RECOMMEND[Recommendation Services]
    end

    subgraph MCP["MCP Integration Layer"]
        SERVER[Remote MCP Server]
        TOOLS[Eight Commerce Tools]
        JWT[JWT Authentication]
    end

    subgraph Data["Data and External Services"]
        DB[(PostgreSQL / SQLite)]
        GEO[Geocoding Service]
        WEATHER[Open-Meteo / WeatherAPI]
    end

    U --> UI
    UI --> CHAT
    UI --> DISC
    UI --> CART
    UI --> TRACK

    CHAT --> AGENT
    AGENT --> INTENT
    AGENT --> CONTEXT
    AGENT <--> GEMINI

    AGENT --> SERVER
    SERVER --> JWT
    SERVER --> TOOLS
    TOOLS --> API

    UI --> API
    API --> AUTH
    API --> REST
    API --> ORDER
    API --> GUARD
    API --> RECOMMEND

    AUTH --> DB
    REST --> DB
    ORDER --> DB
    GUARD --> DB
    RECOMMEND --> DB

    AUTH --> GEO
    RECOMMEND --> WEATHER
```

---

## 3. Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| Backend | Python, FastAPI |
| AI Model | Gemini |
| AI Orchestration | Custom Genie agent |
| Tool Integration | MCP Python SDK, Streamable HTTP |
| Authentication | JWT |
| Database | PostgreSQL (deployed), SQLite (local development) |
| HTTP Communication | HTTPX |
| Weather Data | Open-Meteo, WeatherAPI fallback |
| Geocoding | Nominatim |
| Frontend Deployment | Vercel |
| Backend and MCP Deployment | Render |

---

## 4. Frontend Architecture

The frontend is responsible for the user experience and communication with the backend.

It is built using React, TypeScript, and Vite.

### Main frontend responsibilities

- User registration and login.
- User profile and preference management.
- Restaurant discovery and filtering.
- Menu browsing and dish selection.
- Conversational AI ordering.
- Voice-based interaction.
- Cart management and order confirmation.
- Group ordering.
- Live order tracking.
- Time-based and weather-based food suggestions.

### Frontend communication

The frontend communicates with the FastAPI backend through HTTP API requests.

Authenticated requests include the user's JWT token. The frontend displays the responses returned by the backend and does not independently determine whether an order is valid.

The conversational interface sends natural-language messages to the Genie agent, which handles intent recognition, context, and tool orchestration.

---

## 5. Backend Architecture

The backend is implemented using FastAPI and contains the core business logic.

It acts as the trusted execution layer for commerce operations.

### Main backend responsibilities

**Authentication and user profiles**
- Registration and login.
- JWT-based authentication.
- User-specific profile management.
- Dietary preferences, allergens, city, address, and budget.

**Restaurant and menu management**
- Restaurant discovery.
- Restaurant availability.
- Menu retrieval.
- Dish search and filtering.
- Cuisine and price-based filtering.
- Delivery ETA calculation.

**Cart and order management**
- Add items to cart.
- View cart.
- Calculate order totals.
- Generate order previews.
- Place confirmed orders.
- Track orders.
- Cancel eligible orders.

**Business validation**
- Validate user permissions.
- Enforce dietary and allergen restrictions.
- Enforce budget constraints.
- Validate restaurant availability.
- Enforce order quantity limits.
- Validate order confirmation ownership and expiry.

### Backend request flow

```mermaid
flowchart TD
    A[Incoming API Request]
    B[JWT Authentication]
    C{Authenticated?}
    D[Reject Request]
    E[Identify User]
    F[Validate Request]
    G[Apply Business Rules]
    H[Execute Service Logic]
    I[(Database)]
    J[Return Structured Response]

    A --> B
    B --> C
    C -->|No| D
    C -->|Yes| E
    E --> F
    F --> G
    G --> H
    H --> I
    I --> J
```

The backend remains responsible for enforcing critical business rules, regardless of whether a request originates from the frontend or an AI tool.

---

## 6. AI Agent Architecture

The Genie agent provides the natural-language interface to the commerce system.

It uses Gemini for language understanding and response generation, combined with application-side intent recognition, conversation context, and structured tool execution.

### Agent responsibilities

1. Receive the user's natural-language message.
2. Understand the requested food-ordering operation.
3. Recognize the relevant intent.
4. Extract useful entities and constraints.
5. Consider conversation context and user preferences.
6. Decide whether additional information is required.
7. Invoke the appropriate commerce tool.
8. Interpret the structured tool response.
9. Generate a conversational response.

### Agent processing flow

```mermaid
flowchart TD
    A[User Message]
    B[Intent Recognition]
    C[Extract Entities and Constraints]
    D[Load Conversation Context]
    E{Information Sufficient?}
    F[Ask Clarifying Question]
    G[Select Appropriate Tool]
    H[Invoke MCP Tool]
    I[Receive Tool Result]
    J[Generate Natural Language Response]
    K[Update Conversation Context]
    L[Display Response]

    A --> B
    B --> C
    C --> D
    D --> E
    E -->|No| F
    F --> A
    E -->|Yes| G
    G --> H
    H --> I
    I --> J
    J --> K
    K --> L
```

### Multi-turn conversation

The agent supports multi-turn interactions instead of requiring users to provide every detail in one message.

For example:

- User: "Find me some vegetarian food."
- Genie: Displays matching restaurants and dishes.
- User: "Something spicy under ₹300."
- Genie: Applies the additional constraints.
- User: "Add the second dish to my cart."
- Genie: Uses the available conversation context to identify the intended selection.

The agent also uses recent non-cancelled orders as preference hints. These preferences do not override explicit user instructions or mandatory profile restrictions.

### Streaming responses

The conversational interface supports streaming replies and readable tool-call traces, allowing users to follow the agent's progress during a request.

---

## 7. MCP Server Architecture

Twiggy Genie uses the Model Context Protocol to expose food-ordering functionality as structured tools.

The MCP server is deployed separately from the frontend and provides a remote Streamable HTTP endpoint.

### MCP integration

The AI agent interacts with the commerce system through MCP tools. Each tool represents a specific business operation.

The MCP server handles incoming tool requests, authentication, argument validation, and forwarding operations to the commerce backend.

### Exposed MCP tools

| Tool | Responsibility |
|---|---|
| `search_restaurants` | Search restaurants using location and food preferences |
| `get_menu` | Retrieve a restaurant's available menu |
| `add_to_cart` | Add selected dishes to the user's cart |
| `view_cart` | Retrieve the current cart |
| `preview_order` | Calculate and display an order preview |
| `place_order` | Place an explicitly confirmed order |
| `track_order` | Retrieve order tracking information |
| `cancel_order` | Cancel an eligible order |

### MCP request flow

```mermaid
sequenceDiagram
    participant U as User
    participant A as Genie Agent
    participant M as MCP Server
    participant B as FastAPI Backend
    participant D as Database

    U->>A: Natural-language request
    A->>M: Authenticated tool request
    M->>M: Validate JWT and arguments
    M->>B: Execute commerce operation
    B->>B: Apply business rules
    B->>D: Read or update data
    D-->>B: Database result
    B-->>M: Structured response
    M-->>A: Tool result
    A-->>U: Conversational response
```

### Why MCP?

MCP provides a standardized interface between the AI agent and application capabilities.

This architecture makes it possible to expose the same commerce operations to compatible AI assistants without requiring each assistant to implement its own integration with the backend.

---

## 8. Authentication and Authorization

Authentication is implemented using JWT-based access tokens.

The system uses authenticated requests to identify users and restrict access to user-specific operations.

### Authentication flow

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant A as FastAPI
    participant D as Database

    U->>F: Login credentials
    F->>A: Authentication request
    A->>D: Validate user credentials
    D-->>A: User record
    A->>A: Generate JWT
    A-->>F: Authentication token
    F-->>U: Authenticated session

    U->>F: Perform protected operation
    F->>A: Request with JWT
    A->>A: Validate token and user identity
    A->>D: Execute authorized operation
    D-->>A: Result
    A-->>F: API response
```

### Authorization controls

- Protected operations require authentication.
- User-specific data is accessed using the authenticated user's identity.
- Order ownership is checked before tracking or cancellation.
- MCP requests use JWT authentication.
- Pending order confirmations are associated with their owner.
- A confirmation belonging to another user cannot be reused.

---

## 9. Order Lifecycle and Confirmation Architecture

Order placement is designed around explicit user confirmation.

The agent cannot place an order simply because the user expressed interest in a dish.

The system first creates an order preview containing the selected items and calculated total. The user must explicitly confirm the preview before the backend proceeds with order placement.

### Order lifecycle

```mermaid
stateDiagram-v2
    [*] --> Browsing
    Browsing --> CartCreated
    CartCreated --> PreviewGenerated
    PreviewGenerated --> AwaitingConfirmation

    AwaitingConfirmation --> PreviewGenerated: User modifies cart
    AwaitingConfirmation --> Placed: Valid confirmation
    AwaitingConfirmation --> Expired: Confirmation TTL exceeded

    Placed --> Accepted
    Placed --> Cancelled: Eligible cancellation
    Accepted --> Preparing
    Preparing --> OutForDelivery
    OutForDelivery --> Delivered

    Cancelled --> [*]
    Expired --> [*]
    Delivered --> [*]
```

### Confirmation safeguards

- The order preview is generated before placement.
- The user explicitly confirms the displayed order.
- Confirmation records have a limited validity period.
- Pending confirmation ownership is persisted.
- The preview total is persisted and validated.
- Stale or cross-user confirmations are rejected.
- Cancellation is restricted to eligible order states.

This ensures that the AI agent cannot independently bypass the order confirmation process.

---

## 10. Guardrails and Business Rules

The system implements application-side guardrails to ensure safe and predictable food-ordering operations.

### Dietary and allergen restrictions

The user's dietary profile and declared allergens are considered during restaurant and dish selection.

The backend validates these constraints rather than relying only on the language model's interpretation.

### Budget restrictions

The system considers the user's configured budget and requested price limits when processing food searches and order operations.

High-value orders require an additional confirmation step.

### Other business safeguards

| Guardrail | Implementation |
|---|---|
| Dietary restrictions | Validate against the user's profile |
| Allergen restrictions | Reject incompatible dishes |
| Budget restrictions | Validate prices and order totals |
| High-value orders | Require additional confirmation |
| Restaurant availability | Prevent orders from unavailable restaurants |
| Cart quantity | Enforce supported quantity limits |
| Order ownership | Validate the authenticated user |
| Confirmation expiry | Reject expired confirmations |
| Prompt injection | Treat restaurant and menu content as untrusted data |
| Cancellation | Allow only eligible order states |

### Prompt injection protection

Restaurant names, dish descriptions, and other externally supplied content are treated as untrusted data.

Such content cannot override system instructions, user restrictions, authentication rules, or backend business logic.

The backend remains the final authority for sensitive commerce operations.

---

## 11. Database Architecture

The application uses a relational database to persist user, restaurant, menu, cart, and order-related information.

PostgreSQL is used for the deployed environment, while SQLite supports local development and evaluation workflows.

### Main logical data domains

- **Users:** Authentication information and user profiles.
- **Restaurants:** Restaurant information, locations, availability, and cuisine.
- **Dishes:** Menu items, prices, and food attributes.
- **Carts:** User-selected dishes and quantities.
- **Orders:** Confirmed order information and lifecycle state.
- **Order items:** Individual dishes associated with orders.
- **Group orders:** Information required to support collaborative ordering.
- **Confirmation data:** Pending confirmation ownership, preview total, and expiry information.

### Logical relationship diagram

```mermaid
erDiagram
    USERS ||--o{ CARTS : owns
    USERS ||--o{ ORDERS : places
    RESTAURANTS ||--o{ DISHES : offers
    RESTAURANTS ||--o{ ORDERS : receives
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : selected
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : ordered
    USERS ||--o{ GROUP_ORDERS : participates

    USERS {
        int id
        string email
        string city
        string dietary_preference
        string allergens
        float budget
    }

    RESTAURANTS {
        int id
        string name
        string city
        bool is_open
    }

    DISHES {
        int id
        string name
        float price
        string category
    }

    CARTS {
        int id
        int user_id
    }

    ORDERS {
        int id
        int user_id
        int restaurant_id
        string status
        float total
    }
```

*Note: This is a conceptual relationship diagram showing the main data domains, not a complete representation of every database column or constraint.*

---

## 12. Recommendation Architecture

Twiggy Genie provides recommendations using user preferences, food attributes, time of day, and weather information.

### Preference-based recommendations

The system considers:

- Dietary preferences.
- Declared allergens.
- Budget.
- City and location.
- Requested cuisine.
- Spice preference.
- Recent non-cancelled orders as optional preference hints.

### Time-based suggestions

The application can recommend food based on the time of day, making suggestions more relevant to typical meal occasions.

### Weather-based suggestions

Weather-based recommendations use:

1. Open-Meteo as the primary weather data source.
2. WeatherAPI as a fallback source.

The recommendation logic uses available weather information to suggest relevant food options.

### Recommendation flow

```mermaid
flowchart TD
    A[Recommendation Request]
    B[Load User Profile]
    C[Identify Time and Location]
    D[Retrieve Weather Information]
    E{Primary Weather Available?}
    F[Use Open-Meteo]
    G[Use WeatherAPI Fallback]
    H[Apply Dietary and Allergen Rules]
    I[Apply Budget and Food Preferences]
    J[Generate Relevant Suggestions]
    K[Return Recommendations]

    A --> B
    A --> C
    C --> D
    D --> E
    E -->|Yes| F
    E -->|No| G
    F --> H
    G --> H
    B --> H
    H --> I
    I --> J
    J --> K
```

The recommendation layer does not bypass the backend's mandatory dietary, allergen, and budget validations.

---

## 13. Location and Delivery ETA Architecture

The system uses saved user location information to estimate delivery time.

Geocoding is performed using Nominatim when location information is provided during profile setup or updates.

ETA calculation considers:

- Straight-line distance between available coordinates.
- A road-distance adjustment factor.
- Assumed average travel speed.
- Restaurant dish preparation time.

The calculation uses the following approximation:

**Estimated delivery time = Adjusted travel time + Preparation time**

The distance adjustment factor is 1.3, and the assumed average travel speed is 25 km/h.

If usable saved coordinates are unavailable, the system indicates that ETA is unavailable rather than generating an unsupported estimate.

---

## 14. Voice and Group Ordering

### Voice ordering

The frontend supports voice-based interaction using browser speech capabilities.

The voice experience includes speech input and speech output, allowing users to interact with Genie through spoken requests and responses.

The recognized speech is processed through the same agent and commerce architecture as typed messages.

```mermaid
flowchart LR
    A[User Speech]
    B[Speech Recognition]
    C[Text Message]
    D[Genie Agent]
    E[Commerce Tools]
    F[Response Text]
    G[Speech Synthesis]
    H[Spoken Response]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> D
    D --> F
    F --> G
    G --> H
```

### Group ordering

Group ordering allows multiple participants to contribute to a shared food-ordering workflow.

The group-ordering functionality is integrated into the application while retaining the existing commerce validation and confirmation rules.

Individual selections remain subject to the platform's normal menu, pricing, and ordering constraints.

---

## 15. Live Order Tracking

Order tracking is available through the commerce backend and integrated into the conversational interface.

The user can request the status of an existing order, and the agent retrieves the latest available information using the `track_order` MCP tool.

The response is presented in the chat interface, allowing users to follow order progress without leaving the conversation.

---

## 16. Evaluation Architecture

Twiggy Genie includes an evaluation runner to test the agent and commerce workflows against a collection of sample intents.

The evaluation framework measures:

- Task success.
- Constraint violations.
- Tool-call count.
- Response latency.
- Token usage and cost diagnostics where available.

The evaluation dataset covers multiple food-ordering scenarios and includes adversarial examples for guardrail testing.

### Evaluation flow

```mermaid
flowchart TD
    A[Evaluation Dataset]
    B[Load Test User and Scenario]
    C[Execute Agent Request]
    D[Agent Intent Recognition]
    E[MCP Tool Execution]
    F[Backend Validation]
    G[Capture Result]
    H[Calculate Metrics]
    I[Generate Evaluation Report]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    F --> G
    G --> H
    H --> I
```

The evaluation runner helps identify failures in intent recognition, tool selection, business-rule enforcement, and overall task completion.

---

## 17. Deployment Architecture

The application is deployed using separate hosting environments for the frontend and backend services.

| Component | Deployment Platform |
|---|---|
| React frontend | Vercel |
| FastAPI commerce backend | Render |
| Remote MCP server | Render |
| Production database | PostgreSQL |

### Public endpoints

| Component | Endpoint |
|---|---|
| Frontend | https://twiggy-genie-mu-plum.vercel.app/ |
| MCP server | https://twiggy-genie-mcp-4g1o.onrender.com |
| MCP endpoint | https://twiggy-genie-mcp-4g1o.onrender.com/mcp |

The frontend communicates with the commerce backend, while compatible MCP clients can connect to the remote MCP endpoint using the supported authentication mechanism.

---

## 18. Security Considerations

Security is implemented across the application rather than being delegated to the AI model.

Key considerations include:

- JWT-based authentication.
- User-specific authorization.
- Ownership validation for order operations.
- Protected MCP tool execution.
- Backend-side business-rule enforcement.
- Explicit confirmation before order placement.
- Expiring pending confirmations.
- Validation of cart and order inputs.
- Protection against prompt injection through untrusted restaurant and menu content.
- Separation of AI-generated decisions from trusted backend execution.

The AI agent assists with understanding user intent, but the backend controls the actual commerce operations.

---

## 19. Design Decisions

### Why FastAPI?

FastAPI provides a lightweight, asynchronous Python framework suitable for building structured APIs and integrating Python-based AI components.

### Why MCP?

MCP provides a standardized tool interface that allows compatible AI assistants to access the food-ordering functionality without requiring separate custom integrations for every assistant.

### Why separate the MCP server from the commerce backend?

Separating the MCP interface from core commerce logic keeps tool integration independent of business-rule implementation. The same backend operations can be accessed through the frontend API and MCP integration.

### Why use explicit order confirmation?

AI-generated interpretations can be incomplete or ambiguous. Requiring a preview and explicit confirmation ensures that the user retains control over purchases.

### Why enforce guardrails in the backend?

Language models are probabilistic. Critical restrictions must be enforced by deterministic application logic rather than relying solely on prompts or generated responses.

### Why support multiple weather sources?

Using a primary weather provider with a fallback improves the availability of weather-based recommendation functionality.

---

## 20. Future Improvements

Potential future enhancements include:

- Additional external restaurant and delivery integrations.
- More advanced recommendation ranking.
- Improved real-time delivery status integrations.
- Expanded multilingual conversational support.
- More comprehensive automated integration testing.
- Additional observability and performance monitoring.
- More detailed analytics for agent evaluation.

---

## 21. Summary

Twiggy Genie uses a modular architecture combining conversational AI, authenticated commerce APIs, and MCP-based tool integration.

The frontend provides a unified food-ordering experience, the Genie agent translates natural-language requests into structured operations, the MCP server exposes commerce capabilities to AI assistants, and the FastAPI backend enforces business rules and executes trusted operations.

By separating AI reasoning from transaction execution, the system supports natural-language food ordering while maintaining authentication, authorization, user consent, and application-level guardrails.

**Twiggy Genie demonstrates how MCP can connect conversational AI assistants to a real, stateful commerce application through structured and authenticated tools.**

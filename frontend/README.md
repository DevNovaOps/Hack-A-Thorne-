# VeriShield AI — Frontend (PS8)

AI-Based Fake Identity & Document Screening System.

## Tech Stack
- **React 19** (JavaScript / JSX) + **Vite**
- **Vanilla CSS3** (Custom properties, Dark & Light themes)
- **React Router DOM** (17 lazy-loaded routes + ProtectedRoute)
- **Recharts** (Area charts, Donut charts, Bar charts)
- **Lucide React** (UI Icons)
- **Axios** (Centralized in `src/services/api.js`)

## Commands
```bash
cd frontend
npm install
npm run dev
npm run lint
npm run build
```

## Architecture
- `public/assets/videos/homepage-background.mp4` & `homepage-background-light.mp4` — Real HTML5 hero `<video>` backgrounds
- `src/pages/<page-name>/` — Dedicated `.jsx`, `.css`, and `.js` files per page (17 pages total)
- `src/common/styles/` — Variables, themes (`#070B18` dark & `#F5F8FF` light), typography, animations, responsive rules
- `src/common/components/` — Reusable UI primitives (`Navbar`, `Sidebar`, `Footer`, `StatCard`, `RiskBadge`, `DataTable`, `Modal`, `ScreeningStepper`, `PassportGraphic`, `ThemeToggle`)
- `src/common/layouts/` — `PublicLayout`, `DashboardLayout`, `AuthLayout`
- `src/context/` — `ThemeContext`, `AuthContext`, `ScreeningContext` (shared 8-stage workflow identity state)
- `src/services/` & `src/data/` — API-ready Axios services with realistic demo datasets (`Emily Rose Carter`, `Rahman Bin Idris`)

## Demo Access
Visit `/login` and click **Continue with Demo Officer Access** (or sign in with `officer.tan@verishield.gov` and any 4+ char password in demo mode). Public registration is disabled by specification.

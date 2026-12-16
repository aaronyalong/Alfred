import { Link, Route, Routes, useLocation } from "react-router-dom";

import { LogoMark } from "./components/Logo";
import { AboutYouPage } from "./pages/AboutYouPage";
import { CoursePage } from "./pages/CoursePage";
import { CoursesPage } from "./pages/CoursesPage";
import { NewSetPage } from "./pages/NewSetPage";
import { SetPage } from "./pages/SetPage";

export function App() {
  const { pathname } = useLocation();
  const inAboutYou = pathname.startsWith("/about-you");
  return (
    <>
      <header className="header">
        <div className="header-inner">
          <Link to="/" className="brand">
            <LogoMark size={32} />
            alfred
          </Link>
          <nav aria-label="Main" className="nav">
            {/* Courses covers the home page and every course's pages. */}
            <Link to="/" className="nav-link" aria-current={inAboutYou ? undefined : "page"}>
              Courses
            </Link>
            <Link
              to="/about-you"
              className="nav-link"
              aria-current={inAboutYou ? "page" : undefined}
            >
              About you
            </Link>
          </nav>
        </div>
      </header>
      <main className="main">
        <Routes>
          <Route path="/" element={<CoursesPage />} />
          <Route path="/courses/:courseId" element={<CoursePage />} />
          <Route path="/courses/:courseId/new" element={<NewSetPage />} />
          <Route path="/about-you" element={<AboutYouPage />} />
          <Route path="/sets/:setId" element={<SetPage />} />
          <Route path="*" element={<p className="muted">This page doesn't exist.</p>} />
        </Routes>
      </main>
    </>
  );
}

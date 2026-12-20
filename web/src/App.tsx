import { Suspense, lazy } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { LogoMark } from "./components/Logo";
import { SessionBar } from "./components/SessionBar";
import { Loading } from "./components/Status";
import { AboutYouPage } from "./pages/AboutYouPage";
import { CoursePage } from "./pages/CoursePage";
import { CoursesPage } from "./pages/CoursesPage";
import { DrillsPage } from "./pages/DrillsPage";
import { FullInterviewPage, FullInterviewStart } from "./pages/FullInterviewPage";
import { NewSetPage } from "./pages/NewSetPage";
import { MockInterviewPage } from "./pages/MockInterviewPage";
import { SetPage } from "./pages/SetPage";
import { HomePage } from "./pages/HomePage";
import { TrackPage } from "./pages/TrackPage";

// The editor and its Python runner load only when a coding problem is opened.
const CodingPage = lazy(() =>
  import("./pages/CodingPage").then((module) => ({ default: module.CodingPage })),
);

export function App() {
  const { pathname } = useLocation();
  // Courses covers every course's pages and, as before, quiz sets.
  const section =
    pathname === "/"
      ? "home"
      : pathname.startsWith("/about-you")
        ? "about-you"
        : ["/drills", "/mock", "/coding", "/interview"].some((p) => pathname.startsWith(p))
          ? "drills"
          : "courses";
  const current = (name: typeof section) => (section === name ? "page" : undefined);
  return (
    <>
      <header className="header">
        <div className="header-inner">
          <Link to="/" className="brand">
            <LogoMark size={32} />
            alfred
          </Link>
          <nav aria-label="Main" className="nav">
            <Link to="/" className="nav-link" aria-current={current("home")}>
              Home
            </Link>
            <Link to="/courses" className="nav-link" aria-current={current("courses")}>
              Courses
            </Link>
            <Link to="/drills" className="nav-link" aria-current={current("drills")}>
              Interview prep
            </Link>
            <Link to="/about-you" className="nav-link" aria-current={current("about-you")}>
              About you
            </Link>
          </nav>
        </div>
      </header>
      <SessionBar />
      <main className="main">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/today" element={<Navigate to="/" replace />} />
          <Route path="/courses" element={<CoursesPage />} />
          <Route path="/courses/:courseId" element={<CoursePage />} />
          <Route path="/courses/:courseId/new" element={<NewSetPage />} />
          <Route path="/drills" element={<DrillsPage />} />
          <Route path="/drills/:trackId" element={<TrackPage />} />
          <Route path="/about-you" element={<AboutYouPage />} />
          <Route path="/sets/:setId" element={<SetPage />} />
          <Route path="/mock/:interviewId" element={<MockInterviewPage />} />
          <Route path="/interview" element={<FullInterviewStart />} />
          <Route path="/interview/:interviewId" element={<FullInterviewPage />} />
          <Route
            path="/coding/:problemId"
            element={
              <Suspense fallback={<Loading error={null} />}>
                <CodingPage />
              </Suspense>
            }
          />
          <Route path="*" element={<p className="muted">This page doesn't exist.</p>} />
        </Routes>
      </main>
    </>
  );
}

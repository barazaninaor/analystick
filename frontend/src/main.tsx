import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, Navigate, Outlet, RouterProvider, ScrollRestoration, useLocation } from "react-router-dom";
import { useLoggedIn } from "./auth";
import { Footer } from "./components/Footer";
import { NavBar } from "./components/NavBar";
import { Home } from "./pages/Home";
import "./styles.css";

const Stock = lazy(() => import("./pages/Stock"));
const Login = lazy(() => import("./pages/Login"));
const Knowledge = lazy(() => import("./pages/Knowledge"));

function Layout() {
  return (
    <>
      <NavBar />
      <main>
        <Suspense fallback={<div className="loading"><div className="spinner" /></div>}>
          <Outlet />
        </Suspense>
      </main>
      <Footer />
      <ScrollRestoration />
    </>
  );
}

function RequireLogin() {
  const { pathname, hash } = useLocation();
  return useLoggedIn() ? <Outlet /> : <Navigate to="/login" replace state={{ from: pathname + hash }} />;
}

const Missing = () => (
  <div className="page narrow center">
    <h1 className="main-title">Page not found</h1>
    <Link className="btn" to="/">Go to the start page</Link>
  </div>
);

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Home /> },
      { element: <RequireLogin />, children: [{ path: "/stock/:symbol", element: <Stock /> }, { path: "/knowledge", element: <Knowledge /> }] },
      { path: "/login", element: <Login /> },
      { path: "*", element: <Missing /> },
    ],
  },
], { basename: import.meta.env.BASE_URL });

createRoot(document.getElementById("root")!).render(<StrictMode><RouterProvider router={router} /></StrictMode>);

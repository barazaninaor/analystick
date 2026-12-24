import { useState } from "react";
import { NavLink } from "react-router-dom";
import { logOut } from "../api";
import { useLoggedIn } from "../auth";

export function NavBar() {
  const [open, setOpen] = useState(false);
  const loggedIn = useLoggedIn();
  const close = () => setOpen(false);
  return (
    <nav className="navbar">
      <NavLink to="/" className="brand" onClick={close}>
        <img src={`${import.meta.env.BASE_URL}icon.svg`} alt="" width={52} height={52} />
        <span>Analystick</span>
      </NavLink>
      <button className="nav-toggle" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span /><span /><span />
      </button>
      <div className={`nav-links ${open ? "open" : ""}`}>
        <NavLink to="/" end onClick={close}>Analyze</NavLink>
        <NavLink to="/portfolios" onClick={close}>Portfolios</NavLink>
        <NavLink to="/correlations" onClick={close}>Correlations</NavLink>
        <NavLink to="/knowledge" onClick={close}>Knowledge</NavLink>
        {loggedIn ? <button type="button" onClick={() => { close(); logOut(); }}>Log out</button> : <NavLink to="/login" onClick={close}>Log in</NavLink>}
      </div>
    </nav>
  );
}

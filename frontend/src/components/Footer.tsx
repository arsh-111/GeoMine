import { ATTRIBUTION, CITATIONS } from "../lib/format";

export function Footer() {
  return (
    <footer className="footer">
      <span>{ATTRIBUTION}</span> <span className="small">{CITATIONS}</span>{" "}
      <span className="small">Basemap &copy; OpenStreetMap contributors.</span>
    </footer>
  );
}

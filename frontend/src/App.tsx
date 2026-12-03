import { Route, Routes } from "react-router-dom";
import Dashboard from "./admin/Dashboard";
import Shopper from "./shopper/Shopper";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Shopper />} />
      <Route path="/admin/*" element={<Dashboard />} />
    </Routes>
  );
}

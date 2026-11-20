import { HashRouter, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import Home from './pages/Home';
import Previsoes from './pages/Previsoes';
import Modelos from './pages/Modelos';
import Regioes from './pages/Regioes';
import Metodologia from './pages/Metodologia';

export default function App() {
  return (
    <HashRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="previsoes" element={<Previsoes />} />
          <Route path="modelos" element={<Modelos />} />
          <Route path="regioes" element={<Regioes />} />
          <Route path="metodologia" element={<Metodologia />} />
          <Route path="*" element={<Home />} />
        </Route>
      </Routes>
    </HashRouter>
  );
}

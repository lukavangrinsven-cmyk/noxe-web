const express = require('express');
const cors    = require('cors');
const xlsx    = require('xlsx');
const path    = require('path');
const fs      = require('fs');

const app     = express();
const PORT    = 3000;
const FILE    = path.join(__dirname, 'opiniones.xlsx');

app.use(cors());
app.use(express.json());
app.use(express.static(__dirname));

// Load or create workbook
function getWorkbook() {
  if (fs.existsSync(FILE)) {
    return xlsx.readFile(FILE);
  }
  const wb = xlsx.utils.book_new();
  const ws = xlsx.utils.aoa_to_sheet([['Nombre', 'Opinión', 'Fecha']]);
  xlsx.utils.book_append_sheet(wb, ws, 'Opiniones');
  return wb;
}

// GET all comments to show on the page
app.get('/api/comentarios', (req, res) => {
  const wb = getWorkbook();
  const ws = wb.Sheets['Opiniones'];
  const rows = xlsx.utils.sheet_to_json(ws);
  res.json(rows);
});

// POST a new comment
app.post('/api/comentarios', (req, res) => {
  const { nombre, opinion } = req.body;
  if (!nombre || !opinion) {
    return res.status(400).json({ error: 'Nombre y opinión son obligatorios.' });
  }

  const wb = getWorkbook();
  const ws = wb.Sheets['Opiniones'];

  const fecha = new Date().toLocaleString('es-ES', { timeZone: 'Europe/Madrid' });
  xlsx.utils.sheet_add_aoa(ws, [[nombre.trim(), opinion.trim(), fecha]], { origin: -1 });

  xlsx.writeFile(wb, FILE);
  res.json({ ok: true });
});

app.listen(PORT, () => {
  console.log(`Servidor corriendo en http://localhost:${PORT}`);
});

import { ArrowUpDown } from 'lucide-react';
import './DataTable.css';

export default function DataTable({
  columns = [],
  rows = [],
  sortKey,
  sortDir,
  onSort,
  emptyMessage = 'No records match the current filter.',
}) {
  return (
    <div className="vs-table-wrap" role="region" aria-label="Data table" tabIndex={0}>
      <table className="vs-table">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key} style={col.width ? { width: col.width } : undefined}>
                {col.sortable && onSort ? (
                  <button
                    type="button"
                    className={`vs-table__sort ${sortKey === col.key ? 'is-sorted' : ''}`}
                    onClick={() => onSort(col.key)}
                  >
                    <span>{col.label}</span>
                    <ArrowUpDown size={13} aria-hidden="true" />
                    {sortKey === col.key && (
                      <span className="sr-only">({sortDir === 'asc' ? 'ascending' : 'descending'})</span>
                    )}
                  </button>
                ) : (
                  <span>{col.label}</span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="vs-table__empty">
                {emptyMessage}
              </td>
            </tr>
          ) : (
            rows.map((row, index) => (
              <tr key={row.id || index}>
                {columns.map((col) => (
                  <td key={col.key}>
                    {col.render ? col.render(row) : row[col.key]}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

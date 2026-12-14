const API_BASE_URL = '/api/v1';
/**
 * Service for file conversion operations (CSV ↔ JSON)
 */
export const convertService = {
  /**
   * Convert CSV file to JSON
   */
  async csvToJson(file: File): Promise<Blob> {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${API_BASE_URL}/convert/csv-to-json`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || `Failed to convert CSV to JSON: ${response.statusText}`);
    }

    return response.blob();
  },

  /**
   * Convert JSON file to CSV
   */
  async jsonToCsv(file: File): Promise<Blob> {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${API_BASE_URL}/convert/json-to-csv`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || `Failed to convert JSON to CSV: ${response.statusText}`);
    }

    return response.blob();
  },
};


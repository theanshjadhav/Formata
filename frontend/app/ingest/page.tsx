'use client';

import { UploadBox } from '@/components/UploadBox';
import { parseFile } from '@/utils/fileParser';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { fileCache } from '@/utils/fileCache';

export default function IngestPage() {
  const router = useRouter();
  const [isParsing, setIsParsing] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const handleFileSelect = async (file: File) => {
    setIsParsing(true);
    setError(null);
    
    try {
      // Parse file client-side for preview (no API call yet)
      const parsedData = await parseFile(file);
      
      // Generate a temporary preview ID (not a real job_id yet)
      const previewId = `preview_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
      
      // Store file in memory cache instead of sessionStorage
      fileCache.set(previewId, file);
      
      // Store metadata and parsed data in sessionStorage for preview page
      const fileData = {
        previewId,
        fileName: file.name,
        fileType: file.name.split('.').pop()?.toLowerCase(),
        fileSize: file.size,
        parsedData,
        uploadedAt: new Date().toISOString(),
      };
      
      // Store only metadata in sessionStorage (not the file itself)
      sessionStorage.setItem(`preview_data_${previewId}`, JSON.stringify(fileData));
      
      // Navigate to preview with preview_id in params
      router.push(`/preview/${previewId}`);
    } catch (err) {
      console.error('File parsing failed:', err);
      setError(err instanceof Error ? err : new Error('Failed to parse file'));
    } finally {
      setIsParsing(false);
    }
  };

  return (
    <main className="tool-page">
      <h1>Import <em>data</em></h1>
      <p>Upload a CSV, Excel or JSON file to preview and filter your data.</p>
      
      <div className="w-full max-w-2xl">
        <UploadBox
          onFileSelect={handleFileSelect}
        />
      </div>
      
      {isParsing && (
        <p className="mt-4 text-sm text-gray-500 center">
          Processing...
        </p>
      )}
      
      {error && (
        <p className="mt-4 text-sm text-red-500 center">
          {error.message}
        </p>
      )}
    </main>
  );
}


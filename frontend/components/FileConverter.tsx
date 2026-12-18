'use client';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { convertService } from '@/services/convert.service';
import { useCallback, useState } from 'react';

interface FileConverterProps {
  onConvert?: (result: { data: string; format: 'csv' | 'json'; filename: string }) => void;
}

export function FileConverter({ onConvert }: FileConverterProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [targetFormat, setTargetFormat] = useState<'csv' | 'json'>('json');
  const [isConverting, setIsConverting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);

  const handleFileChange = useCallback(
    (event: React.ChangeEvent<HTMLInputElement>) => {
      const file = event.target.files?.[0];
      if (file) {
        setSelectedFile(file);
        setError(null);
        // Auto-detect target format based on file extension
        const extension = file.name.split('.').pop()?.toLowerCase();
        if (extension === 'csv') {
          setTargetFormat('json');
        } else if (extension === 'json') {
          setTargetFormat('csv');
        }
      }
    },
    []
  );

  const handleConvert = useCallback(async () => {
    if (!selectedFile) {
      setError('Please select a file');
      return;
    }

    setIsConverting(true);
    setError(null);
    setDownloadUrl(null);

    try {
      let blob: Blob;
      
      // Use the specific conversion endpoints
      if (targetFormat === 'json') {
        blob = await convertService.csvToJson(selectedFile);
      } else {
        blob = await convertService.jsonToCsv(selectedFile);
      }
      
      // Create download URL from the blob
      const url = URL.createObjectURL(blob);
      setDownloadUrl(url);
      
      // If onConvert callback is provided, read the blob as text and call it
      if (onConvert) {
        const text = await blob.text();
        onConvert({
          data: text,
          format: targetFormat,
          filename: `${selectedFile.name.split('.')[0]}.${targetFormat === 'json' ? 'json' : 'csv'}`,
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Conversion failed');
    } finally {
      setIsConverting(false);
    }
  }, [selectedFile, targetFormat, onConvert]);

  const handleDownload = useCallback(() => {
    if (downloadUrl && selectedFile) {
      const extension = targetFormat === 'json' ? 'json' : 'csv';
      const originalName = selectedFile.name.split('.')[0];
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = `${originalName}.${extension}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(downloadUrl);
    }
  }, [downloadUrl, selectedFile, targetFormat]);

  return (
    <div className="w-full max-w-2xl space-y-6 flex flex-col items-center">
      <div className="w-full grid gap-2">
        <Label htmlFor="file-input" className="whitespace-nowrap">Source file</Label>
        <Input
          id="file-input"
          type="file"
          accept=".csv,.json"
          onChange={handleFileChange}
          className="w-full min-w-0 h-11"
        />
      </div>

      <div className="w-full grid gap-2">
        <Label htmlFor="target-format" className="whitespace-nowrap">Convert to</Label>
        <Select
          value={targetFormat}
          onValueChange={(value) => setTargetFormat(value as 'csv' | 'json')}
        >
          <SelectTrigger id="target-format" className="w-full min-w-0 h-11">
            <SelectValue placeholder="Select format" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="json">JSON</SelectItem>
            <SelectItem value="csv">CSV</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {error && (
        <div className="p-3 bg-destructive/10 text-destructive rounded-md text-sm w-full text-center">
          {error}
        </div>
      )}

      <div className="flex flex-col items-center gap-4 w-full">
        <Button
          onClick={handleConvert}
          disabled={!selectedFile || isConverting}
          className="w-full"
        >
          {isConverting ? 'Converting...' : 'Convert'}
        </Button>

        {downloadUrl && (
          <Button 
            variant="outline" 
            onClick={handleDownload}
            className="w-full"
          >
            Download
          </Button>
        )}
      </div>
    </div>
  );
}


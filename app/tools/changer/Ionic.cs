// OpenKH packs with a library that its sources don't name. We only unpack.
namespace Ionic.Zlib
{
    public enum CompressionMode { Compress }
    public enum CompressionLevel { Default }

    public class ZlibStream : System.IO.MemoryStream
    {
        public ZlibStream(System.IO.Stream to, CompressionMode mode, CompressionLevel level, bool leaveOpen) => throw new System.NotSupportedException();
    }
}

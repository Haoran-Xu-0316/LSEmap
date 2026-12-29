/** Serve the unchanged campus GLB from bounded static asset segments. */
function acceptsEncoding(request, name) {
  // Cloudflare can normalize Accept-Encoding before the request reaches us.
  const header = request.cf?.clientAcceptEncoding ?? request.headers.get('Accept-Encoding') ?? '';
  return header.split(',').some(value => {
    const [encoding, ...parameters] = value.trim().split(';');
    return encoding.trim().toLowerCase() === name &&
      !parameters.some(parameter => /^q\s*=\s*0(?:\.0*)?$/i.test(parameter.trim()));
  });
}

// The same content-addressed overview is available in two encodings. Read
// the selected asset directly so startup never waits on another manifest.
async function serveOverview(request, env, url) {
  const id = url.searchParams.get('overview');
  if (!/^[a-f0-9]{16}$/.test(id ?? '')) return new Response(null, {status:404});
  let status = 406;
  for (const encoding of ['br', 'gzip']) {
    if (!acceptsEncoding(request, encoding)) continue;
    const suffix = encoding === 'br' ? 'br' : 'gz';
    const path = `/assets/campus-low-bandwidth-delta-${id}.glb.${suffix}`;
    const asset = await env.ASSETS.fetch(new Request(new URL(path, url), {
      method:request.method, headers:{'Accept-Encoding':'identity'},
    }));
    const wrapped = asset.headers.get('Content-Encoding');
    if (asset.status !== 200 || (wrapped && wrapped !== 'identity') || (!asset.body && request.method === 'GET')) {
      await asset.body?.cancel();
      status = 503;
      continue;
    }
    const headers = new Headers({
      'Content-Type':'application/octet-stream', 'Content-Encoding':encoding,
      'Cache-Control':'public, max-age=31536000, immutable', Vary:'Accept-Encoding',
      ETag:`W/"${id}-${encoding}"`, 'X-Content-Type-Options':'nosniff',
    });
    if (request.headers.get('If-None-Match') === headers.get('ETag')) {
      await asset.body?.cancel();
      return new Response(null, {status:304, headers});
    }
    const length = asset.headers.get('Content-Length');
    if (length) headers.set('Content-Length', length);
    return new Response(request.method === 'HEAD' ? null : asset.body, {headers, encodeBody:'manual'});
  }
  return new Response(null, {status, headers:{Vary:'Accept-Encoding', 'Cache-Control':'no-store'}});
}

async function serveBrotli(request, env, url) {
  const selection = url.searchParams.get('br');
  const revision = url.searchParams.get('v');
  const assetHash = url.searchParams.get('h');
  // Current segments are pinned to their compressed bytes. Older clients
  // also pin the native revision, which must still match when supplied.
  const digest = /^[a-f0-9]{64}$/;
  if (!/^(?:(?:mobile-)?[0-3]|mobile)$/.test(selection) ||
      (revision !== null && !digest.test(revision)) ||
      (assetHash !== null && !digest.test(assetHash)) ||
      (revision === null && (selection === 'mobile' || assetHash === null)))
    return new Response(null,{status:404,headers:{'Cache-Control':'no-store'}});
  if (!acceptsEncoding(request, 'br'))
    return new Response(null,{status:406,headers:{Vary:'Accept-Encoding','Cache-Control':'no-store'}});

  const wholeMobile = selection === 'mobile';
  const mobile = selection.startsWith('mobile');
  const index = mobile ? '/models/mobile-campus.json' : '/models/campus-parts.json';
  const response = await env.ASSETS.fetch(new Request(new URL(index,url)));
  if (!response.ok) return new Response(null,{status:503});
  const manifest = await response.json();
  if (revision !== null && manifest.sourceModelSha256 !== revision)
    return new Response(null,{status:404,headers:{'Cache-Control':'no-store'}});
  const indexNumber = Number(selection.at(-1));
  const transport = wholeMobile ? manifest.brotli : manifest.parts?.[indexNumber]?.brotli;
  const pattern = wholeMobile ? /^\/models\/details\/campus-mobile-[a-f0-9]{12}\.glb\.br$/ :
    new RegExp(`^/models/campus-${selection}-[a-f0-9]{12}\\.bin\\.br$`);
  if (!transport || transport.encoding !== 'br' || !pattern.test(transport.path))
    return new Response(null,{status:404});
  if (assetHash !== null && assetHash !== transport.sha256)
    return new Response(null,{status:404,headers:{'Cache-Control':'no-store'}});

  const headers = {
    'Content-Type': wholeMobile ? 'model/gltf-binary' : 'application/octet-stream',
    'Content-Encoding':'br',
    'Content-Length':String(transport.bytes),
    'Cache-Control':'public, max-age=31536000, immutable',
    ETag:`"${transport.sha256}"`,
    Vary:'Accept-Encoding',
    'X-LSE-Model-Transport':'brotli',
    'X-Content-Type-Options':'nosniff',
  };
  if (request.headers.get('If-None-Match') === headers.ETag) return new Response(null,{status:304,headers});
  if (request.method === 'HEAD') return new Response(null,{headers});
  const asset = await env.ASSETS.fetch(new Request(new URL(transport.path,url), {
    headers:{'Accept-Encoding':'identity'},
  }));
  const encoding = asset.headers.get('Content-Encoding');
  if (!asset.ok || !asset.body || (encoding && encoding !== 'identity'))
    return new Response(null,{status:503});
  return new Response(asset.body,{headers,encodeBody:'manual'});
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== '/models/campus.glb') return env.ASSETS.fetch(request);
    if (!['GET', 'HEAD'].includes(request.method)) return new Response(null, {status:405});
    if (url.searchParams.has('overview')) return serveOverview(request, env, url);
    if (url.searchParams.has('br')) return serveBrotli(request,env,url);
    const manifestUrl = new URL('/models/campus-parts.json', url);
    const manifestResponse = await env.ASSETS.fetch(new Request(manifestUrl));
    if (!manifestResponse.ok) return new Response('Campus model unavailable', {status:503});
    const manifest = await manifestResponse.json();
    const headers = {
      'Content-Type':'model/gltf-binary',
      'Content-Length':String(manifest.bytes),
      'Cache-Control':'public, max-age=3600, must-revalidate',
      'ETag':`"${manifest.sha256}"`,
      'X-Content-Type-Options':'nosniff',
    };
    if (request.headers.get('If-None-Match') === headers.ETag) return new Response(null, {status:304, headers});
    if (request.method === 'HEAD') return new Response(null, {headers});
    const responses = await Promise.all(manifest.parts.map(part => env.ASSETS.fetch(new Request(new URL(part.path,url)))));
    if (responses.some(response => !response.ok || !response.body)) return new Response('Campus segment unavailable', {status:503});
    let index=0, reader=null;
    const body = new ReadableStream({
      async pull(controller) {
        try {
          while(index<responses.length){
            reader ??= responses[index].body.getReader();
            const {done,value}=await reader.read();
            if(!done){controller.enqueue(value);return;}
            reader.releaseLock();reader=null;index++;
          }
          controller.close();
        } catch(error) {controller.error(error);}
      },
      async cancel(reason) {
        if(reader) await reader.cancel(reason);
        for(let i=index+(reader?1:0);i<responses.length;i++)await responses[i].body.cancel(reason);
      },
    });
    return new Response(body,{headers});
  },
};

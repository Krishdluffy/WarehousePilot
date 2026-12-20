export type Point=[number,number]
// Approximate port centers for visualization, never navigational coordinates.
export const ports:Record<string,Point>={
 Mumbai:[18.94,72.85], 'Nhava Sheva':[18.95,72.95], Mundra:[22.74,69.71], Kandla:[23.01,70.22],
 Chennai:[13.1,80.3], Kochi:[9.96,76.26], Kolkata:[22.54,88.31], Haldia:[22.04,88.09],
 Visakhapatnam:[17.69,83.29], Mangalore:[12.93,74.81], Goa:[15.41,73.8], Tuticorin:[8.75,78.2],
 Dubai:[25.27,55.28], 'Jebel Ali':[25.01,55.06], 'Abu Dhabi':[24.53,54.38], Doha:[25.29,51.55],
 Muscat:[23.63,58.57], Salalah:[16.95,54.01], Karachi:[24.82,66.97], Colombo:[6.95,79.84],
 Chittagong:[22.3,91.8], Singapore:[1.26,103.82], 'Port Klang':[3,101.39], Jakarta:[-6.1,106.88],
 Bangkok:[13.7,100.58], Manila:[14.6,120.96], 'Ho Chi Minh City':[10.76,106.73],
 Shanghai:[31.25,121.56], Ningbo:[29.9,121.85], Shenzhen:[22.56,114.26], Guangzhou:[23.05,113.5],
 'Hong Kong':[22.3,114.13], Qingdao:[36.02,120.22], Busan:[35.1,129.06], Tokyo:[35.61,139.79],
 Yokohama:[35.45,139.65], Osaka:[34.65,135.41], Sydney:[-33.97,151.22], Melbourne:[-37.83,144.91],
 Perth:[-32.05,115.74], Auckland:[-36.84,174.77], Rotterdam:[51.94,4.14], Antwerp:[51.3,4.29],
 Hamburg:[53.52,9.95], London:[51.5,0.48], Felixstowe:[51.95,1.31], Valencia:[39.44,-0.32],
 Barcelona:[41.34,2.16], Marseille:[43.32,5.35], Genoa:[44.41,8.89], Piraeus:[37.94,23.63],
 Istanbul:[41,29], Suez:[29.95,32.56], 'Port Said':[31.26,32.31], Jeddah:[21.48,39.15],
 Mombasa:[-4.05,39.63], Durban:[-29.87,31.04], 'Cape Town':[-33.91,18.43], Lagos:[6.45,3.37],
 'New York':[40.67,-74.05], 'Los Angeles':[33.73,-118.26], 'Long Beach':[33.75,-118.21],
 Seattle:[47.59,-122.35], 'San Francisco':[37.79,-122.39], Houston:[29.73,-95.26], Miami:[25.77,-80.16],
 Vancouver:[49.3,-123.11], Montreal:[45.53,-73.53], Santos:[-23.96,-46.3], 'Buenos Aires':[-34.59,-58.36]
}
const aliases:Record<string,string>={bombay:'Mumbai',inbom:'Mumbai',jnpt:'Nhava Sheva',jnpa:'Nhava Sheva',inNSA:'Nhava Sheva',cochin:'Kochi',madras:'Chennai',vizag:'Visakhapatnam',tuticorin:'Tuticorin',chattogram:'Chittagong',nyc:'New York',la:'Los Angeles',sgsin:'Singapore',aejea:'Jebel Ali',aedxb:'Dubai',nLrtm:'Rotterdam'}
const names=new Map([...Object.keys(ports).map(n=>[n.toLowerCase(),n] as const),...Object.entries(aliases).map(([k,n])=>[k.toLowerCase(),n] as const)])
export function port(s:string){
 const key=s.split(',')[0].trim().toLowerCase().replace(/\s+/g,' ')
 return names.get(key)??names.get(key.replace(/^port of | port$/g,''))
}
export function path(a:string,b:string):Point[]{
 const start=ports[a], end=ports[b]
 const demo:Point[]=[ports.Mumbai,[18.78,72.66],[19.6,69],[21.8,64],[24.3,59.3],[26.58,56.6],[26.6,56.15],[25.63,55.33],ports.Dubai]
 if(a==='Mumbai'&&b==='Dubai')return demo
 if(b==='Mumbai'&&a==='Dubai')return demo.reverse()
 const lng=end[1]+360*Math.round((start[1]-end[1])/360)
 return [start,[end[0],lng]]
}

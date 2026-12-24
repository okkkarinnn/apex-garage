// Что сайту нужно от three.js. Из этого файла собирается vendor/three/three.bundle.min.js:
//   npm i three@0.188 esbuild
//   npx esbuild scripts/three-entry.js --bundle --minify --format=esm --legal-comments=none --outfile=vendor/three/three.bundle.min.js
export {
  ACESFilmicToneMapping, BackSide, Box3, BoxGeometry, CanvasTexture, Color, CompressedCubeTexture,
  DataUtils, DirectionalLight, DoubleSide, Group, HalfFloatType, ImageBitmapLoader,
  LinearFilter, LinearMipmapLinearFilter, MathUtils, Mesh, MeshBasicMaterial, PCFShadowMap,
  PerspectiveCamera, PlaneGeometry, PMREMGenerator, RepeatWrapping, RGBAFormat, Scene,
  SRGBColorSpace, Texture, TextureLoader, Vector3, WebGLRenderer,
} from 'three';
export { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
export { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
export { OrbitControls } from 'three/addons/controls/OrbitControls.js';
